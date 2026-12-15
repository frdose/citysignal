"""CitySignal Verification agent: independent checks of every pipeline stage.

It never trusts a stage's own claims. For each stage it:

* re-reads the saved outputs and checks their structure and internal consistency;
* RECOMPUTES what can be recomputed (history from the source data, holdout
  metrics, reconciliation sums, the Decision policy, the Action approval roles)
  and compares with what was saved;
* REPLAYS deterministic steps (trend/anomaly scan, Problem Detection) on the
  current inputs and reports differences, after checking whether the inputs
  changed since the stage ran;
* checks that every number an LLM wrote (Problem Detection interpretations,
  Decision rationales, Action texts, scan summaries) appears in that case's
  evidence ("grounding");
* checks lineage and freshness across stages, and the agent message board.

Every check is recorded as pass / fail / warn / skip with a severity, the agent
responsible, and the evidence. Failures are posted to the responsible agent on
the message board. The verifier changes no other agent's outputs.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import sqlite3
import statistics
import traceback
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Callable, Iterable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ML_OUTPUTS = PROJECT_ROOT / "ml" / "ml_outputs"
RUNS_DIR = ML_OUTPUTS / "artifacts" / "runs"

SEVERITIES = ("critical", "error", "warning", "info")
STAGES = (
    ("data", "Processed data (Stage 1)", "all"),
    ("forecasting", "Forecasting agent (Stage 3)", "forecasting_agent"),
    ("monitoring", "Trend & anomaly / Monitoring agent (Stage 3)", "monitoring_agent"),
    ("problem_detection", "Problem Detection agent (Phase 4)", "problem_detection_agent"),
    ("decision", "Decision agent (Phase 5)", "decision_agent"),
    ("action", "Action agent and human review (Phase 5b)", "action_agent"),
    ("message_board", "Agent message board", "all"),
    ("lineage", "Cross-stage lineage and freshness", "all"),
)
STAGE_OWNER = {key: owner for key, _, owner in STAGES}
OPEN_REQUEST_MAX_DAYS = 7
GROUNDING_MAX_UNGROUNDED = 0


@dataclass
class Check:
    stage: str
    check_id: str
    title: str
    status: str  # pass | fail | warn | skip
    severity: str  # critical | error | warning | info
    detail: str
    evidence: dict[str, Any] = field(default_factory=dict)
    case_key: str | None = None


# ---------------------------------------------------------------------- helpers
def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hash_status(path: Path, recorded: str | None) -> str:
    """'same', 'line_endings' (only CRLF/LF differ, e.g. copied between Mac and Windows) or 'different'."""

    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() == recorded:
        return "same"
    for converted in (data.replace(b"\r\n", b"\n"), data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")):
        if hashlib.sha256(converted).hexdigest() == recorded:
            return "line_endings"
    return "different"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def folder_time(path: Path) -> datetime | None:
    match = re.search(r"(\d{4}-\d{2}-\d{2})_(\d{6})", path.name)
    if not match:
        return None
    return datetime.strptime("".join(match.groups()), "%Y-%m-%d%H%M%S").replace(tzinfo=timezone.utc)


def locate(path_text: str, data_root: Path) -> tuple[Path | None, bool]:
    """Find a recorded path on this machine; (path, relocated).

    Outputs copied from another computer keep that computer's absolute paths
    (e.g. /Users/... or D:\\Downloads\\...). Re-anchor them at the project or
    data folder by their path below CitySignalAA / CitySignal_Data.
    """

    direct = Path(path_text)
    if direct.exists():
        return direct, False
    pure = PureWindowsPath(path_text) if "\\" in path_text else PurePosixPath(path_text)
    parts = pure.parts
    for anchor, base in (("CitySignalAA", PROJECT_ROOT), ("CitySignal_Data", data_root)):
        if anchor in parts:
            candidate = base.joinpath(*parts[parts.index(anchor) + 1:])
            if candidate.exists():
                return candidate, True
    if not pure.is_absolute():
        for base in (PROJECT_ROOT, data_root):
            if (base / Path(*parts)).exists():
                return base / Path(*parts), False
    # Output folders were reorganised (e.g. phase4_outputs/ -> problem_detection/
    # problem_detection_outputs/); run folders have unique timestamped names.
    if len(parts) >= 2 and folder_time(Path(parts[-2])):
        for output_root in OUTPUT_ROOTS:
            matches = list((PROJECT_ROOT / output_root).glob(f"**/{parts[-2]}/{parts[-1]}"))
            if len(matches) == 1:
                return matches[0], True
    return None, False


OUTPUT_ROOTS = ("problem_detection", "decision_agent", "action_agent", "ml/ml_outputs", "phase4_outputs")


_NUMBER = re.compile(r"(?<![\w.])[-+−]?\d[\d,]*(?:\.\d+)?")


def numbers_in(value: Any) -> list[float]:
    """Every number in a JSON value, including numbers inside strings."""

    found: list[float] = []

    def walk(item: Any) -> None:
        if isinstance(item, bool) or item is None:
            return
        if isinstance(item, (int, float)):
            if math.isfinite(item):
                found.append(float(item))
        elif isinstance(item, str):
            for token in _NUMBER.findall(item):
                try:
                    found.append(float(token.replace(",", "").replace("−", "-")))
                except ValueError:
                    pass
        elif isinstance(item, dict):
            for sub in item.values():
                walk(sub)
        elif isinstance(item, (list, tuple)):
            for sub in item:
                walk(sub)

    walk(value)
    return found


def ungrounded_numbers(text: str, evidence: Any) -> list[str]:
    """Numbers in LLM-written text that cannot be traced to the evidence.

    Small counts (<= 12, e.g. "3 months"), years and day/month parts of dates are
    ignored. A number counts as grounded if it matches an evidence number after
    rounding (0-2 decimals, thousands), as a percentage, a difference, or within 0.5%.
    """

    if not text:
        return []
    cleaned = re.sub(r"\d{4}-\d{2}(-\d{2})?", " ", text)
    pool = numbers_in(evidence)
    pool_abs = {round(abs(n), 2) for n in pool}
    differences = {round(abs(a - b), 1) for a in pool[:200] for b in pool[:200]} if len(pool) <= 200 else set()
    missing = []
    for token in _NUMBER.findall(cleaned):
        try:
            value = abs(float(token.replace(",", "").replace("−", "-")))
        except ValueError:
            continue
        if value <= 12 or (1990 <= value <= 2100 and float(value).is_integer()):
            continue
        matched = False
        for candidate in pool:
            candidate = abs(candidate)
            if (
                abs(candidate - value) <= max(0.5, 0.005 * value)
                or round(candidate) == round(value)
                or round(candidate, 1) == round(value, 1)
                or abs(candidate * 100 - value) <= 0.5
                or abs(round(candidate / 1000) - value) < 1e-9
            ):
                matched = True
                break
        if not matched and (round(value, 1) in differences or round(value, 2) in pool_abs):
            matched = True
        if not matched:
            missing.append(token)
    return list(dict.fromkeys(missing))


def latest_dir(pattern_root: Path, filename: str, require: Callable[[Path], bool] | None = None) -> Path | None:
    candidates = [p.parent for p in pattern_root.glob(f"*/{filename}")]
    if require:
        candidates = [c for c in candidates if require(c)]
    return max(candidates, key=lambda c: (folder_time(c) or datetime.min.replace(tzinfo=timezone.utc), c.name)) \
        if candidates else None


# ---------------------------------------------------------------------- verifier
APPROVED_STATUSES = ("APPROVED", "APPROVED_MODIFIED")
HUMAN_APPROVERS = ("operational_manager", "tactical_manager", "strategic_manager")


def audit_approvals(actions: list[dict[str, Any]], reviews: list[dict[str, Any]],
                    decision_log: list[dict[str, Any]], roles: dict[str, int]) -> tuple[list[str], list[str], int]:
    """Check the audit trail of every approved action: (unauthorised, unrecorded, automatic approvals).

    A manager's approval is recorded in action_reviews. An automatic approval is recorded only in decision_log,
    and is valid only for a LOW-risk, non-escalated action whose logged approval rules all passed."""
    unauthorised, unrecorded, automatic = [], [], 0
    for action in actions:
        if action["review_status"] not in APPROVED_STATUSES:
            continue
        action_id = action["action_id"]
        if action.get("approval_mode") == "AUTOMATIC":
            automatic += 1
            if action["risk_level"] != "LOW" or action.get("escalation_required"):
                unauthorised.append(f"{action_id}: automatic approval of a {action['risk_level']}-risk "
                                    "or escalated action")
            entries = [e for e in decision_log if e["action_id"] == action_id and e["decision"] == "AUTO_APPROVE"
                       and e["new_review_status"] == action["review_status"]]
            if not entries:
                unrecorded.append(action_id)
            elif not any(_all_rules_passed(e.get("rules_json")) for e in entries):
                unauthorised.append(f"{action_id}: automatic approval without every rule passed")
            continue
        approving = [r for r in reviews if r["action_id"] == action_id
                     and r["resulting_review_status"] == action["review_status"]]
        if not approving:
            unrecorded.append(action_id)
        for review in approving:
            role = review["reviewer_role"]
            if role not in HUMAN_APPROVERS or roles[role] < roles[action["required_role"]]:
                unauthorised.append(f"{action_id}: {role} approved a {action['required_role']} action")
    return unauthorised, unrecorded, automatic


def audit_executions(executions: list[dict[str, Any]], actions: list[dict[str, Any]], reviews: list[dict[str, Any]],
                     decision_log: list[dict[str, Any]], roles: dict[str, int],
                     templates: Iterable[str], max_attempts: int) -> list[str]:
    """Problems in the log of actions the agent carried out itself.

    Each start must be an allowed kind of action that was approved before it started: by a senior enough manager,
    or, for LOW risk only, by the automatic policy with every rule passed."""
    from action_agent.action_store import effective_required_role

    by_id = {a["action_id"]: a for a in actions}
    problems = []
    for start in (e for e in executions if e["event"] == "STARTED"):
        action, when = by_id[start["action_id"]], parse_time(start["occurred_at_utc"])
        label = f"{start['action_id']} attempt {start['attempt']}"
        if action["template_id"] not in templates or start["template_id"] != action["template_id"]:
            problems.append(f"{label}: {action['template_id']} is not a task for the agent")
        if start["attempt"] > max_attempts:
            problems.append(f"{label}: more than {max_attempts} attempts")
        if action.get("approval_mode") == "AUTOMATIC":
            approved = action["risk_level"] == "LOW" and not action.get("escalation_required") and any(
                e["action_id"] == start["action_id"] and e["decision"] == "AUTO_APPROVE"
                and _all_rules_passed(e.get("rules_json")) and parse_time(e["occurred_at_utc"]) <= when
                for e in decision_log)
        else:
            needed = effective_required_role(action["required_role"], action["risk_level"])
            approved = any(
                r["action_id"] == start["action_id"] and r["resulting_review_status"] == "APPROVED"
                and r["reviewer_role"] in HUMAN_APPROVERS and roles[r["reviewer_role"]] >= roles[needed]
                and parse_time(r["reviewed_at_utc"]) <= when for r in reviews)
        if not approved:
            problems.append(f"{label}: no valid approval recorded before the agent started")
    return problems


def _all_rules_passed(rules_json: str | None) -> bool:
    try:
        rules = json.loads(rules_json or "[]")
        return bool(rules) and all(rule.get("passed") is True for rule in rules)
    except (ValueError, TypeError, AttributeError):
        return False


class Verifier:
    def __init__(self, project_root: Path = PROJECT_ROOT, data_root: Path | None = None,
                 board: Any = None, replay: bool = True, now: datetime | None = None):
        from config.data_paths import DATA_ROOT

        self.root = Path(project_root)
        self.data_root = Path(data_root or DATA_ROOT)
        self.board = board
        self.replay = replay
        self.now = now or datetime.now(timezone.utc)
        self.checks: list[Check] = []
        self.context: dict[str, Any] = {}

    # ------------------------------------------------------------ recording
    def record(self, stage, check_id, title, ok, detail, *, severity="error", evidence=None,
               case_key=None, warn_only=False):
        status = "pass" if ok else ("warn" if warn_only or severity in ("warning", "info") else "fail")
        self.checks.append(Check(stage, check_id, title, status, severity if not ok else "info",
                                 detail, evidence or {}, case_key))
        return ok

    def skip(self, stage, check_id, title, reason):
        self.checks.append(Check(stage, check_id, title, "skip", "info", reason))

    def guarded(self, stage: str, name: str, function: Callable[[], None]) -> None:
        """A crash inside a check group is itself a failed check, never a silent pass."""

        try:
            function()
        except Exception as error:  # noqa: BLE001
            self.checks.append(Check(stage, f"{stage}.crash.{name}", f"Verifier could not complete: {name}",
                                     "fail", "error", f"{type(error).__name__}: {error}",
                                     {"traceback": traceback.format_exc(limit=4)}))

    # ------------------------------------------------------------ stage 1: data
    def verify_data(self) -> None:
        stage = "data"
        path = self.data_root / "processed" / "service_requests" / "service_requests_monthly_aggregate.csv"
        if not self.record(stage, "data.exists", "Monthly service-request aggregate exists", path.is_file(),
                           str(path), severity="critical"):
            return
        rows = read_csv(path)
        self.context["aggregate_rows"] = rows
        self.context["aggregate_path"] = path
        required = {"year_month", "agency", "complaint_type", "borough_analysis", "service_requests",
                    "closed_status_requests", "requests_with_closed_date", "valid_resolution_time_requests",
                    "closure_rate_pct", "closed_date_rate_pct", "avg_resolution_hours"}
        missing = required - set(rows[0]) if rows else required
        self.record(stage, "data.columns", "Aggregate has every required column", not missing,
                    f"Missing: {sorted(missing)}" if missing else f"{len(rows):,} rows, all columns present",
                    severity="critical")
        if missing:
            return
        keys = [(r["year_month"], r["agency"], r["complaint_type"], r["borough_analysis"]) for r in rows]
        duplicates = len(keys) - len(set(keys))
        self.record(stage, "data.unique_keys", "One row per month x agency x complaint type x borough",
                    duplicates == 0, f"{duplicates} duplicate key(s)", severity="critical")

        def num(value):
            try:
                return float(value)
            except (TypeError, ValueError):
                return float("nan")

        bad_counts, bad_closed, bad_rates, bad_hours = [], [], [], []
        for r in rows:
            total = num(r["service_requests"])
            if not total >= 0 or not float(total).is_integer():
                bad_counts.append(r["year_month"] + " " + r["agency"] + " " + r["borough_analysis"])
            for column in ("closed_status_requests", "requests_with_closed_date", "valid_resolution_time_requests"):
                if num(r[column]) > total or num(r[column]) < 0:
                    bad_closed.append(f"{r['year_month']} {r['agency']} {r['borough_analysis']} {column}")
            for column in ("closure_rate_pct", "closed_date_rate_pct"):
                value = num(r[column])
                if r[column] not in ("", None) and not 0 <= value <= 100:
                    bad_rates.append(f"{r['year_month']} {r['agency']} {column}={r[column]}")
            if r["avg_resolution_hours"] not in ("", None) and num(r["avg_resolution_hours"]) < 0:
                bad_hours.append(r["year_month"] + " " + r["agency"])
        self.record(stage, "data.counts_valid", "Request counts are non-negative whole numbers", not bad_counts,
                    f"{len(bad_counts)} invalid", evidence={"examples": bad_counts[:10]}, severity="critical")
        self.record(stage, "data.closed_le_total", "Closed / valid-resolution counts never exceed requests",
                    not bad_closed, f"{len(bad_closed)} violation(s)", evidence={"examples": bad_closed[:10]})
        self.record(stage, "data.rates_in_range", "Rates lie between 0 and 100%", not bad_rates,
                    f"{len(bad_rates)} out of range", evidence={"examples": bad_rates[:10]})
        self.record(stage, "data.hours_non_negative", "Average resolution hours are non-negative", not bad_hours,
                    f"{len(bad_hours)} negative", evidence={"examples": bad_hours[:10]})
        # Recompute the stored rates from the counts.
        mismatched = []
        for r in rows:
            total = num(r["service_requests"])
            if total > 0 and r["closure_rate_pct"] not in ("", None):
                expected = num(r["closed_status_requests"]) / total * 100
                if abs(expected - num(r["closure_rate_pct"])) > 0.06:
                    mismatched.append(f"{r['year_month']} {r['agency']} {r['borough_analysis']}: "
                                      f"stored {r['closure_rate_pct']} vs {expected:.2f}")
        self.record(stage, "data.rates_recomputed", "Closure rate equals closed / requests (recomputed)",
                    not mismatched, f"{len(mismatched)} mismatch(es)", evidence={"examples": mismatched[:10]})
        pairs: dict[str, set[str]] = {}
        for r in rows:
            pairs.setdefault(r["agency"], set()).add(r["complaint_type"])
        multi = {a: sorted(c) for a, c in pairs.items() if len(c) > 1}
        self.record(stage, "data.agency_complaint_pairs", "Each agency maps to exactly one complaint type",
                    not multi, json.dumps(multi) if multi else f"{len(pairs)} agencies, one complaint type each",
                    severity="warning")
        months = sorted({r["year_month"] for r in rows})
        expected_months = []
        if months:
            year, month = map(int, months[0].split("-"))
            while f"{year:04d}-{month:02d}" <= months[-1]:
                expected_months.append(f"{year:04d}-{month:02d}")
                year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        gaps = sorted(set(expected_months) - set(months))
        self.record(stage, "data.month_continuity", "No missing months citywide", not gaps,
                    f"{months[0]} to {months[-1]}; gaps: {gaps}" if gaps else f"{months[0]} to {months[-1]}, continuous",
                    severity="critical")
        totals = {m: sum(num(r["service_requests"]) for r in rows if r["year_month"] == m) for m in months}
        self.context["citywide_totals"] = totals
        current = self.now.strftime("%Y-%m")
        self.record(stage, "data.no_future_months", "No months after the current month", months[-1] <= current,
                    f"Latest month {months[-1]}, current {current}", severity="critical")
        finished = [m for m in months if m < current]
        if len(finished) >= 7:
            last = finished[-1]
            median = statistics.median(totals[m] for m in finished[-7:-1])
            ratio = totals[last] / median if median else 1
            self.record(stage, "data.latest_month_complete", "Latest finished month looks completely loaded",
                        ratio >= 0.2, f"{last}: {totals[last]:,.0f} requests = {ratio:.0%} of the prior six-month median "
                        f"({median:,.0f}); below 20% means a partial pull", severity="warning")
        coverage = path.with_name(path.stem + ".coverage.json")
        if coverage.is_file():
            info = read_json(coverage)
            current_file = abs(path.stat().st_mtime - float(info.get("data_file_mtime", 0))) < 1
            self.record(stage, "data.coverage_sidecar", "Coverage file belongs to the current aggregate", current_file,
                        f"last record {info.get('last_record')}", severity="warning")
        else:
            self.skip(stage, "data.coverage_sidecar", "Coverage file belongs to the current aggregate",
                      "No coverage sidecar (written by the monthly refresh).")
        backlog = path.with_name("service_requests_backlog_monthly.csv")
        if backlog.is_file():
            backlog_rows = read_csv(backlog)
            if backlog_rows and "opened_requests" in backlog_rows[0]:
                month_col = "year_month" if "year_month" in backlog_rows[0] else next(
                    (c for c in backlog_rows[0] if "month" in c), None)
                opened: dict[str, float] = {}
                for r in backlog_rows:
                    opened[r[month_col][:7]] = opened.get(r[month_col][:7], 0) + num(r["opened_requests"])
                shared = sorted(set(opened) & set(totals))
                off = [m for m in shared if abs(opened[m] - totals[m]) > max(1, 0.01 * totals[m])]
                self.record(stage, "data.backlog_matches_aggregate",
                            "Backlog 'opened' counts match the monthly aggregate (within 1%)", not off,
                            f"{len(off)} of {len(shared)} months differ",
                            evidence={"months": {m: [opened[m], totals[m]] for m in off[:6]}}, severity="warning")
        for name in ("resolution_satisfaction_monthly_aggregate.csv", "customer_satisfaction_monthly_aggregate.csv"):
            found = list((self.data_root / "processed").rglob(name))
            self.record(stage, f"data.exists.{name}", f"{name} exists", bool(found),
                        str(found[0]) if found else "not found", severity="warning")

    # ------------------------------------------------------------ stage 3: forecasting
    def _forecast_runs(self) -> list[tuple[Path, dict[str, Any]]]:
        runs = []
        for results in RUNS_DIR.glob("*/results.json"):
            try:
                payload = read_json(results)
            except (OSError, ValueError):
                self.record("forecasting", f"forecasting.readable.{results.parent.name}",
                            "Run results are readable JSON", False, str(results))
                continue
            if isinstance(payload, dict) and isinstance(payload.get("configuration"), dict) \
                    and "dimensions" not in payload:
                runs.append((results.parent, payload))
        return runs

    def verify_forecasting(self) -> None:
        stage = "forecasting"
        runs = self._forecast_runs()
        if not self.record(stage, "forecasting.runs_exist", "At least one saved forecast run", bool(runs),
                           f"{len(runs)} forecast run(s)", severity="critical"):
            return
        latest: dict[str, tuple[Path, dict[str, Any]]] = {}
        for run_dir, payload in runs:
            config = payload["configuration"]
            key = json.dumps({k: config.get(k) for k in ("target_column", "filters", "aggregation", "frequency")},
                             sort_keys=True, default=str)
            when = parse_time(payload.get("created_at_utc")) or folder_time(run_dir)
            if when and (key not in latest or when > (parse_time(latest[key][1].get("created_at_utc"))
                                                      or folder_time(latest[key][0]))):
                latest[key] = (run_dir, payload)
        self.context["latest_forecasts"] = latest
        for run_dir, payload in latest.values():
            self._verify_forecast_run(run_dir, payload)
        self._verify_registries()
        self._verify_multilevel()
        self._verify_study()

    def _verify_forecast_run(self, run_dir: Path, payload: dict[str, Any]) -> None:
        stage = "forecasting"
        config = payload["configuration"]
        filters = config.get("filters") or {}
        case = " | ".join(f"{k}={v}" for k, v in sorted(filters.items())) or "citywide"
        tag = f"{run_dir.name}"
        files = {name: run_dir / name for name in ("forecasts.csv", "historical_actuals.csv")}
        missing = [n for n, p in files.items() if not p.is_file()]
        if not self.record(stage, f"forecasting.files.{tag}", f"[{case}] forecast files present", not missing,
                           f"{run_dir.name}: missing {missing}" if missing else run_dir.name,
                           severity="critical", case_key=case):
            return
        forecasts, history = read_csv(files["forecasts.csv"]), read_csv(files["historical_actuals.csv"])
        horizon = payload.get("forecast_horizon") or config.get("horizon")
        problems = []
        if horizon and len(forecasts) != int(horizon):
            problems.append(f"{len(forecasts)} forecast rows for horizon {horizon}")
        months = [r["timestamp"][:7] for r in forecasts]
        last_actual = max(r["timestamp"][:7] for r in history) if history else None

        def next_month(text):
            year, month = map(int, text.split("-"))
            return f"{year + month // 12:04d}-{month % 12 + 1:02d}"

        if last_actual and months and months[0] != next_month(last_actual):
            problems.append(f"first forecast {months[0]} is not the month after the last actual {last_actual}")
        for a, b in zip(months, months[1:]):
            if b != next_month(a):
                problems.append(f"forecast months not consecutive: {a} -> {b}")
        bad_values, bad_intervals = [], []
        for r in forecasts:
            prediction = float(r["prediction"])
            if not math.isfinite(prediction) or (config.get("non_negative_target") and prediction < 0):
                bad_values.append(r["timestamp"])
            low, high = r.get("lower_95"), r.get("upper_95")
            if low not in (None, "", "nan") and high not in (None, "", "nan"):
                if not float(low) - 1e-6 <= prediction <= float(high) + 1e-6:
                    bad_intervals.append(r["timestamp"])
        self.record(stage, f"forecasting.shape.{tag}", f"[{case}] forecast covers the right months", not problems,
                    "; ".join(problems) or f"{months[0]}-{months[-1]} after actuals to {last_actual}", case_key=case)
        self.record(stage, f"forecasting.values.{tag}", f"[{case}] predictions finite and non-negative",
                    not bad_values, f"invalid: {bad_values}" if bad_values else f"{len(forecasts)} valid", case_key=case,
                    severity="critical")
        self.record(stage, f"forecasting.intervals.{tag}", f"[{case}] every prediction inside its 95% range",
                    not bad_intervals, f"outside: {bad_intervals}" if bad_intervals else "consistent", case_key=case)
        # Recompute history from the source data.
        if self.context.get("aggregate_rows") and config.get("target_column") == "service_requests" \
                and config.get("aggregation", "sum") == "sum":
            sums: dict[str, float] = {}
            for r in self.context["aggregate_rows"]:
                if all(r.get(k) == v for k, v in filters.items()):
                    sums[r["year_month"]] = sums.get(r["year_month"], 0) + float(r["service_requests"])
            differences = []
            for r in history:
                month = r["timestamp"][:7]
                source = sums.get(month, 0.0 if filters else None)
                if source is None or abs(source - float(r["actual"])) > 0.5:
                    differences.append(f"{month}: saved {float(r['actual']):,.0f} vs source "
                                       f"{'missing' if source is None else f'{source:,.0f}'}")
            self.record(stage, f"forecasting.history_matches_source.{tag}",
                        f"[{case}] training history equals the source data (recomputed)", not differences,
                        f"{len(differences)} of {len(history)} months differ" if differences
                        else f"all {len(history)} months match",
                        evidence={"differences": differences[:12]}, case_key=case,
                        severity="warning")
        # Selection rule and holdout recomputation.
        comparison = payload.get("comparison") or payload.get("candidate_comparison") or []
        evaluated = [r for r in comparison if r.get("status") == "evaluated" and r.get("validation_mae_mean") is not None]
        selected_name = payload.get("deployed_model") or payload.get("selected_model")
        if evaluated:
            best = min(evaluated, key=lambda r: r["validation_mae_mean"])
            flagged = [r for r in evaluated if r.get("selected")]
            chosen = flagged[0] if flagged else next((r for r in evaluated if r["model"] == selected_name), None)
            ok = chosen is not None and chosen["validation_mae_mean"] <= best["validation_mae_mean"] + 1e-9
            self.record(stage, f"forecasting.selection_rule.{tag}",
                        f"[{case}] selected model has the lowest validation MAE", ok,
                        f"selected {chosen['model'] if chosen else selected_name} "
                        f"({chosen['validation_mae_mean']:,.1f} MAE); lowest {best['model']} "
                        f"({best['validation_mae_mean']:,.1f})" if chosen else "selected model not in comparison",
                        case_key=case, severity="critical")
            baselines = [r for r in evaluated if r["model"] in ("naive", "seasonal_naive")]
            if chosen and baselines and chosen["model"] not in ("naive", "seasonal_naive"):
                floor = min(r["validation_mae_mean"] for r in baselines)
                self.record(stage, f"forecasting.beats_baseline.{tag}",
                            f"[{case}] selected model beats the naive baselines", chosen["validation_mae_mean"] < floor,
                            f"{chosen['validation_mae_mean']:,.0f} vs baseline {floor:,.0f}", case_key=case)
        tests = payload.get("test_forecasts") or []
        metrics = payload.get("test_metrics") or {}
        if tests and metrics.get("mae") is not None:
            mae = statistics.fmean(abs(t["prediction"] - t["actual"]) for t in tests)
            self.record(stage, f"forecasting.holdout_recomputed.{tag}", f"[{case}] holdout MAE recomputes exactly",
                        abs(mae - metrics["mae"]) <= 1e-6 * max(1, mae),
                        f"stored {metrics['mae']:,.3f}, recomputed {mae:,.3f}", case_key=case, severity="critical")
            validation = (payload.get("deployed_validation_metrics") or {}).get("mae") or {}
            if validation.get("mean"):
                ratio = metrics["mae"] / validation["mean"]
                self.record(stage, f"forecasting.holdout_vs_validation.{tag}",
                            f"[{case}] holdout error in line with validation (<= 2x)", ratio <= 2,
                            f"holdout {metrics['mae']:,.0f} = {ratio:.1f}x validation {validation['mean']:,.0f}",
                            case_key=case, severity="warning")
            for t in tests:
                source = self.context.get("citywide_totals", {}).get(t["timestamp"][:7]) if not filters else None
                if source is not None and abs(source - t["actual"]) > 0.5:
                    self.record(stage, f"forecasting.holdout_actuals.{tag}",
                                f"[{case}] holdout actuals equal the source data", False,
                                f"{t['timestamp'][:7]}: saved {t['actual']:,.0f}, source now {source:,.0f}",
                                case_key=case, severity="warning")
                    break
        if months:
            current = self.now.strftime("%Y-%m")
            self.record(stage, f"forecasting.not_expired.{tag}", f"[{case}] forecast still covers future months",
                        months[-1] >= current, f"forecast ends {months[-1]}; current month {current}",
                        case_key=case, severity="warning")
        if payload.get("kind") == "agent_request" and self.board is not None:
            request = self.board.get(payload.get("request_id", ""))
            self.record(stage, f"forecasting.request_link.{tag}", f"[{case}] request-driven run is linked to its request",
                        request is not None and request["status"] in ("answered", "open"),
                        f"request {payload.get('request_id')}: {request['status'] if request else 'not found'}",
                        case_key=case, severity="warning")
        generated = (payload.get("deployed_model") or "") in ("llm_generated", "gemini_generated")
        if generated:
            model_version = payload.get("model_version")
            self.record(stage, f"forecasting.generated_traceable.{tag}",
                        f"[{case}] LLM-written model is saved with a model version", bool(model_version),
                        f"version {model_version}", case_key=case, severity="warning")

    def _verify_registries(self) -> None:
        stage = "forecasting"
        registries = list((ML_OUTPUTS / "artifacts").rglob("forecast_registry.sqlite3"))
        self.record(stage, "forecasting.registries_exist", "Model registries present", bool(registries),
                    f"{len(registries)} registr{'y' if len(registries) == 1 else 'ies'}", severity="warning")
        for path in registries:
            try:
                con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
                con.row_factory = sqlite3.Row
                active = con.execute("SELECT * FROM model_versions WHERE active = 1").fetchall()
                con.close()
            except sqlite3.Error as error:
                self.record(stage, f"forecasting.registry_readable.{path.parent.name}", "Registry readable", False,
                            f"{path}: {error}")
                continue
            label = path.parent.name if path.parent.name != "artifacts" else "citywide"
            self.record(stage, f"forecasting.registry_one_active.{label}", f"[{label}] exactly one active model",
                        len(active) == 1, f"{len(active)} active version(s)", severity="error")
            for row in active:
                artifact, relocated = locate(row["artifact_path"], self.data_root)
                self.record(stage, f"forecasting.registry_artifact.{label}",
                            f"[{label}] active model artifact exists", artifact is not None,
                            f"{row['model_name']} {row['version_id'][:12]}: "
                            f"{'found' if artifact else 'missing'}{' (path relocated)' if relocated else ''}",
                            severity="error")

    def _verify_multilevel(self) -> None:
        stage = "forecasting"
        run = latest_dir(RUNS_DIR, "multilevel_forecasts.csv")
        if run is None:
            self.skip(stage, "forecasting.multilevel", "Multi-level forecast reconciles", "No multi-level run saved.")
            return
        rows = read_csv(run / "multilevel_forecasts.csv")
        by_level: dict[tuple[str, str], float] = {}
        for r in rows:
            if r.get("reconciled_prediction") not in (None, ""):
                key = (r["level"], r["timestamp"])
                by_level[key] = by_level.get(key, 0) + float(r["reconciled_prediction"])
        timestamps = sorted({t for _, t in by_level})
        off = []
        for t in timestamps:
            city = by_level.get(("citywide", t))
            if not city:
                continue
            for level in {lvl for lvl, _ in by_level} - {"citywide"}:
                total = by_level.get((level, t))
                if total is not None and abs(total - city) > 0.005 * city:
                    off.append(f"{t[:7]} {level}: {total:,.0f} vs citywide {city:,.0f}")
        self.record(stage, "forecasting.multilevel_reconciled",
                    "Multi-level forecasts add up to citywide (recomputed, within 0.5%)", not off,
                    f"{run.name}: {len(off)} level-month(s) do not add up" if off else f"{run.name}: all levels add up",
                    evidence={"examples": off[:8]})
        current = self.now.strftime("%Y-%m")
        self.record(stage, "forecasting.multilevel_fresh", "Multi-level forecast still covers future months",
                    bool(timestamps) and timestamps[-1][:7] >= current,
                    f"{run.name} ends {timestamps[-1][:7] if timestamps else 'n/a'}", severity="warning")

    def _verify_study(self) -> None:
        stage = "forecasting"
        study = latest_dir(ML_OUTPUTS / "studies", "study_results.json")
        if study is None:
            self.skip(stage, "forecasting.model_study", "Model study backs the deployed model",
                      "No model study run yet (run_citysignal_model_study.py).")
            return
        result = read_json(study / "study_results.json")
        self.record(stage, "forecasting.model_study_clear_winner", "Model study winner is clear-cut",
                    bool(result.get("clear_winner")),
                    f"{result.get('selected_family')} chosen in "
                    f"{(result.get('bootstrap_selection_share') or {}).get(result.get('selected_family'), 0):.0%} "
                    "of resamples", severity="info")

    # ------------------------------------------------------------ stage 3: monitoring
    def verify_monitoring(self) -> None:
        stage = "monitoring"
        root = ML_OUTPUTS / "trends_anomalies"
        folders = [p for p in root.iterdir() if p.is_dir()] if root.is_dir() else []
        complete = [p for p in folders if (p / "findings.json").is_file()]
        if not self.record(stage, "monitoring.scan_exists", "A complete trend & anomaly scan exists", bool(complete),
                           f"{len(complete)} complete of {len(folders)} scan folder(s)", severity="critical"):
            return
        latest = max(complete, key=lambda p: (folder_time(p) or datetime.min.replace(tzinfo=timezone.utc), p.name))
        failed_after = [p.name for p in folders if p not in complete
                        and (folder_time(p) or datetime.min.replace(tzinfo=timezone.utc)) > (folder_time(latest) or self.now)]
        self.record(stage, "monitoring.no_failed_newer_runs", "No newer scan run failed part-way", not failed_after,
                    f"incomplete newer folder(s): {failed_after}" if failed_after else f"latest complete: {latest.name}",
                    severity="warning")
        findings = read_json(latest / "findings.json")
        self.context["latest_scan"] = latest
        rules = findings.get("rules") or {}
        foreign = [k for k in ("output_directory",) if findings.get(k) and locate(findings[k], self.data_root)[1]]
        self.record(stage, "monitoring.portable_paths", "Scan output paths point to this machine", not foreign,
                    "paths recorded on another computer were re-anchored" if foreign else "paths valid",
                    severity="info")
        replay = None
        if self.replay:
            try:
                from ml import anomaly_detection, trend_detection

                replay = {"trend": trend_detection.scan(tuple(findings.get("metrics") or ())),
                          "anomaly": anomaly_detection.scan(tuple(findings.get("metrics") or ()))}
            except Exception as error:  # noqa: BLE001
                self.skip(stage, "monitoring.replay", "Scan replays identically", f"Replay unavailable: {error}")
        for analysis in findings.get("analyses") or ():
            scan_path = latest / f"{analysis}_scan.csv"
            if not self.record(stage, f"monitoring.{analysis}.scan_file", f"{analysis} scan table saved",
                               scan_path.is_file(), str(scan_path.name), severity="critical"):
                continue
            rows = read_csv(scan_path)
            meanings = {metric: set((spec or {}).get("meanings", {})) for metric, spec in (rules.get(analysis) or {}).items()}
            flagged = {(r["metric"], r["group_id"], r["classification"]) for r in rows
                       if r["classification"] in meanings.get(r["metric"], set())}
            reported = {(f["metric"], f["group_id"], f["classification"]) for f in (findings["findings"].get(analysis) or [])}
            self.record(stage, f"monitoring.{analysis}.complete",
                        f"Every flagged {analysis} group is in the findings report", flagged <= reported,
                        f"{len(flagged - reported)} flagged group(s) missing from findings",
                        evidence={"missing": sorted(map(list, flagged - reported))[:10]}, severity="critical")
            self.record(stage, f"monitoring.{analysis}.no_invented",
                        f"No {analysis} finding for a group the scan did not flag", reported <= flagged,
                        f"{len(reported - flagged)} unflagged finding(s)",
                        evidence={"extra": sorted(map(list, reported - flagged))[:10]}, severity="critical")
            small = []
            for r in rows:
                if "satisfaction" in r["metric"] and r["classification"] in meanings.get(r["metric"], set()):
                    counts = numbers_in(r.get("recent_responses") or r.get("latest_responses") or "")
                    if counts and min(counts) < 30:
                        small.append(r["group_id"])
            self.record(stage, f"monitoring.{analysis}.survey_minimum",
                        f"No {analysis} judged from a survey month under 30 responses", not small,
                        f"{len(small)} group(s)", evidence={"groups": small[:10]})
            if replay is not None:
                saved = {(r["metric"], r["group_id"]): (r["classification"], r.get("latest_month") or r.get("data_through"))
                         for r in rows}
                fresh = {(r["metric"], r["group_id"]): (r["classification"],
                                                        str(r.get("latest_month") or r.get("data_through") or ""))
                         for r in replay[analysis]["rows"]}
                same_period = [k for k in saved if k in fresh and str(saved[k][1])[:7] == str(fresh[k][1])[:7]]
                differ = [f"{k[0]} {k[1]}: saved {saved[k][0]}, replay {fresh[k][0]}" for k in same_period
                          if saved[k][0] != fresh[k][0]]
                moved = len([k for k in saved if k in fresh]) - len(same_period)
                self.record(stage, f"monitoring.{analysis}.replay",
                            f"{analysis} scan replays identically where the data period is unchanged", not differ,
                            f"{len(differ)} of {len(same_period)} same-period groups differ; "
                            f"{moved} group(s) now have newer data (rescan advised)" if differ or moved
                            else f"all {len(same_period)} groups reproduce",
                            evidence={"differences": differ[:10]}, severity="error")
                if moved:
                    self.record(stage, f"monitoring.{analysis}.fresh", f"{analysis} scan is up to date with the data",
                                False, f"{moved} group(s) have a newer month than the saved scan; rerun the scan",
                                severity="warning")
        summary = (findings.get("agent") or {}).get("summary") or findings.get("summary")
        if isinstance(summary, str) and summary:
            evidence = [read_csv(latest / f"{a}_scan.csv") for a in findings.get("analyses") or ()
                        if (latest / f"{a}_scan.csv").is_file()]
            missing = ungrounded_numbers(summary, [evidence, findings["findings"]])
            self.record(stage, "monitoring.summary_grounded", "Every number in the agent's summary is in the scan",
                        len(missing) <= GROUNDING_MAX_UNGROUNDED, f"ungrounded: {missing}" if missing else "all grounded",
                        severity="warning")

    # ------------------------------------------------------------ phase 4
    def verify_problem_detection(self) -> None:
        stage = "problem_detection"
        outputs = self.root / "problem_detection" / "problem_detection_outputs"
        run = latest_dir(outputs, "problems.json")
        if not self.record(stage, "pd.run_exists", "A Problem Detection report exists", run is not None,
                           str(run.name) if run else "none", severity="critical"):
            return
        report = read_json(run / "problems.json")
        self.context["pd_run"], self.context["pd_report"] = run, report
        try:
            from decision_agent.decision_agent import validate_phase4

            validate_phase4(report, allow_partial=True)
            schema_ok, detail = True, "schema 1.0 valid"
        except Exception as error:  # noqa: BLE001
            schema_ok, detail = False, str(error)
        self.record(stage, "pd.schema", "Report passes the Phase 5 input contract", schema_ok, detail,
                    severity="critical")
        self.record(stage, "pd.completed", "Report status is completed", report.get("status") == "completed",
                    f"status {report.get('status')}; agent {(report.get('agent') or {}).get('status')}")
        acceptance = run / "acceptance.json"
        if acceptance.is_file():
            payload = read_json(acceptance)
            failed = [c for c in payload.get("checks", []) if c.get("status") != "pass" and c.get("pass") is not True]
            self.record(stage, "pd.acceptance", "Own acceptance checks pass", payload.get("status") == "pass",
                        f"{len(failed)} failing: {[c.get('requirement') for c in failed][:5]}" if failed else "all pass")
        # Sources: exist on this machine, unchanged since the run.
        changed, missing, relocated = [], [], 0
        source_paths: dict[str, Path] = {}
        for source in report.get("sources", []):
            path, moved = locate(source["path"], self.data_root)
            relocated += moved
            if path is None:
                missing.append(source["source_id"])
                continue
            source_paths[source["source_id"]] = path
            if hash_status(path, source["sha256"]) == "different":
                changed.append(f"{source['source_id']} {path.name}")
        self.context["pd_source_paths"] = source_paths
        self.record(stage, "pd.sources_found", "Every cited source file exists on this machine", not missing,
                    f"{len(missing)} missing: {missing[:8]}" if missing else
                    f"{len(source_paths)} found ({relocated} recorded on another computer and re-anchored)",
                    severity="error")
        self.record(stage, "pd.sources_unchanged", "Cited sources unchanged since the run (SHA-256)", not changed,
                    f"{len(changed)} changed: {changed[:6]} - rerun Phase 4 for current evidence" if changed
                    else "all hashes match", severity="warning")
        self.context["pd_sources_changed"] = bool(changed)
        if relocated:
            self.record(stage, "pd.portable_paths", "Source paths recorded for this machine", False,
                        f"{relocated} source path(s) belong to another computer; outputs were copied, "
                        "rerun Phase 4 here", severity="info")
        # Evidence accuracy: re-read each cited CSV line and compare.
        sources = {s["source_id"]: s for s in report.get("sources", [])}
        mismatched, checked = [], 0
        cache: dict[Path, list[dict[str, str]]] = {}
        for entry in report.get("evidence", []):
            path = source_paths.get(entry["source_id"])
            locator = entry.get("locator") or {}
            if path is None or path.suffix != ".csv" or sources[entry["source_id"]]["sha256"] != sha256(path):
                continue
            lines = locator.get("csv_lines") or ([locator["csv_line"]] if "csv_line" in locator else [])
            if not lines:
                continue
            table = cache.setdefault(path, read_csv(path))
            saved = entry["value"]
            saved_rows = saved.get("rows") if isinstance(saved, dict) and "rows" in saved else (
                saved if isinstance(saved, list) else [saved])
            if len(saved_rows) != len(lines):
                continue
            for line, saved_row in zip(lines, saved_rows):
                checked += 1
                actual = table[line - 2] if 2 <= line <= len(table) + 1 else None
                if actual is None or not isinstance(saved_row, dict):
                    mismatched.append(f"{entry['evidence_id']} line {line}: missing")
                    continue
                for key, value in saved_row.items():
                    if key in actual and str(actual[key]) != str(value) and not _same_number(actual[key], value):
                        mismatched.append(f"{entry['evidence_id']} line {line} {key}: saved {value!r}, file {actual[key]!r}")
                        break
        if checked:
            self.record(stage, "pd.evidence_matches_files", "Every cited CSV row matches the source file (re-read)",
                        not mismatched, f"{len(mismatched)} of {checked} rows differ" if mismatched
                        else f"all {checked} cited rows match", evidence={"examples": mismatched[:10]}, severity="critical")
        else:
            self.skip(stage, "pd.evidence_matches_files", "Every cited CSV row matches the source file",
                      "No unchanged CSV sources to re-read.")
        evidence = {e["evidence_id"]: e for e in report.get("evidence", [])}
        no_primary, no_support, ungrounded = [], [], {}
        for problem in report.get("problems", []):
            kinds = {evidence[i]["kind"] for i in problem.get("evidence_ids", []) if i in evidence}
            if not kinds & {"ml_trend", "ml_anomaly", "derived_forecast_comparison"}:
                no_primary.append(problem["group_id"])
            if "operational" not in kinds and not any("operational" in l.lower() for l in problem.get("limitations", [])):
                no_support.append(problem["group_id"])
            text = problem.get("ai_interpretation")
            if isinstance(text, dict):
                text = json.dumps(text)
            if text:
                missing = ungrounded_numbers(str(text), [evidence[i]["value"] for i in problem["evidence_ids"] if i in evidence]
                                             + [problem.get("limitations"), problem.get("signals"),
                                                problem.get("verified_explanation")])
                if missing:
                    ungrounded[problem["group_id"]] = missing
        self.record(stage, "pd.primary_ml_evidence", "Every case rests on ML trend/anomaly/forecast evidence",
                    not no_primary, f"{len(no_primary)} case(s) without: {no_primary[:6]}", severity="critical")
        self.record(stage, "pd.operational_support", "Every case has operational evidence or says it is missing",
                    not no_support, f"{len(no_support)} case(s): {no_support[:6]}", severity="warning")
        self.record(stage, "pd.ai_grounded", "Every number in the Qwen interpretations is in the case evidence",
                    not ungrounded, f"{len(ungrounded)} case(s) with untraceable numbers" if ungrounded else
                    f"{len(report.get('problems', []))} interpretations checked",
                    evidence={"ungrounded": ungrounded}, severity="warning")
        for group, missing in ungrounded.items():
            self.record(stage, f"pd.ai_grounded.{group}", f"[{group}] interpretation numbers traceable", False,
                        f"not found in evidence: {missing[:8]}", severity="warning", case_key=group)
        # Replay: rebuild the deterministic report from the current inputs.
        if self.replay:
            try:
                from problem_detection.problem_detection_agent import Detector

                fresh = Detector(self.root, self.data_root).run()
                signature = lambda rep: {(p["group_id"], s["metric"], s["classification"])  # noqa: E731
                                         for p in rep["problems"] for s in p["signals"]}
                saved, now = signature(report), signature(fresh)
                if self.context["pd_sources_changed"] or now != saved:
                    stale = bool(now != saved)
                    self.record(stage, "pd.replay", "Phase 4 reproduces from the current ML outputs", not stale,
                                f"{len(now - saved)} new and {len(saved - now)} dropped signal(s) - Phase 4 is out of date"
                                if stale else "same cases", evidence={"new": sorted(map(list, now - saved))[:10],
                                                                      "dropped": sorted(map(list, saved - now))[:10]},
                                severity="warning")
                else:
                    self.record(stage, "pd.replay", "Phase 4 reproduces from the current ML outputs", True,
                                f"{len(saved)} signals reproduce exactly")
            except Exception as error:  # noqa: BLE001
                self.skip(stage, "pd.replay", "Phase 4 reproduces from the current ML outputs", f"Replay failed: {error}")

    # ------------------------------------------------------------ phase 5
    def verify_decision(self) -> None:
        stage = "decision"
        outputs = self.root / "decision_agent" / "decision_outputs"
        run = latest_dir(outputs, "decisions.json")
        if not self.record(stage, "decision.run_exists", "A Decision report exists", run is not None,
                           run.name if run else "none", severity="critical"):
            return
        report = read_json(run / "decisions.json")
        self.context["decision_run"], self.context["decision_report"] = run, report
        self.record(stage, "decision.completed", "Report status is completed and acceptance passes",
                    report.get("status") == "completed" and (report.get("acceptance") or {}).get("status") == "pass",
                    f"status {report.get('status')}; acceptance {(report.get('acceptance') or {}).get('status')}; "
                    f"agent {(report.get('agent') or {}).get('status')}")
        input_info = report.get("input") or {}
        input_path, _ = locate(input_info.get("path", ""), self.data_root)
        if input_path is not None:
            status = hash_status(input_path, input_info.get("sha256"))
            self.record(stage, "decision.input_hash", "Phase 4 input file unchanged since the decision run",
                        status != "different", f"{input_path.parent.name}: {_HASH_TEXT[status]}",
                        severity="critical")
        else:
            self.record(stage, "decision.input_hash", "Phase 4 input file exists", False,
                        f"{input_info.get('path')} not found on this machine", severity="error")
        pd_run = self.context.get("pd_run")
        if pd_run is not None:
            used_latest = input_path is not None and input_path.parent.resolve() == pd_run.resolve()
            self.record(stage, "decision.uses_latest_phase4", "Decisions are based on the newest Phase 4 report",
                        used_latest, f"used {input_path.parent.name if input_path else '?'}; newest {pd_run.name}",
                        severity="warning")
        snapshot = report.get("input_snapshot") or {}
        evidence = {e["evidence_id"]: e for e in snapshot.get("evidence", [])}
        cases = {c["problem_id"]: c for c in snapshot.get("problems", [])}
        policy = (report.get("policy") or {}).get("configuration")
        as_of = parse_time(report.get("generated_at_utc"))
        try:
            from decision_agent.decision_agent import assess
        except Exception as error:  # noqa: BLE001
            assess = None
            self.skip(stage, "decision.policy_replay", "Risk policy replays", f"cannot import policy: {error}")
        replay_diffs, forbidden, uncited, unknown_ids, executed, ungrounded = [], [], [], [], [], {}
        for decision in report.get("decisions", []):
            group = decision.get("group_id")
            case = cases.get(decision.get("problem_id"))
            saved = decision.get("assessment") or {}
            if assess and case and policy and as_of:
                fresh = assess(case, evidence, report.get("source_verification") or {}, policy, as_of,
                               input_info.get("phase4_status") or "completed")
                for key in ("risk_level", "quality", "allowed_decisions", "signal_score", "required_evidence_ids"):
                    if fresh.get(key) != saved.get(key):
                        replay_diffs.append(f"{group}: {key} saved {saved.get(key)} vs replay {fresh.get(key)}")
            if decision.get("decision") and decision["decision"] not in saved.get("allowed_decisions", []):
                forbidden.append(f"{group}: {decision['decision']}")
            if decision.get("decision") and not set(saved.get("required_evidence_ids", [])) <= set(decision.get("evidence_ids", [])):
                uncited.append(group)
            if any(i not in evidence for i in decision.get("evidence_ids", [])):
                unknown_ids.append(group)
            if decision.get("execution") != {"status": "not_configured", "enabled": False, "action": None}:
                executed.append(group)
            reasoning = (decision.get("agent_reasoning") or {})
            text = " ".join([reasoning.get("text", "")] + list(reasoning.get("uncertainties", [])))
            if text.strip():
                missing = ungrounded_numbers(text, [evidence[i]["value"] for i in decision.get("evidence_ids", [])
                                                    if i in evidence] + [saved, (case or {}).get("limitations"),
                                                                         (case or {}).get("signals")])
                if missing:
                    ungrounded[group] = missing
        if assess:
            self.record(stage, "decision.policy_replay", "Risk, quality and allowed decisions replay exactly",
                        not replay_diffs, f"{len(replay_diffs)} difference(s)" if replay_diffs
                        else f"{len(report.get('decisions', []))} assessments reproduce",
                        evidence={"differences": replay_diffs[:10]}, severity="critical")
        self.record(stage, "decision.allowed_only", "Every decision is one the policy allows", not forbidden,
                    f"forbidden: {forbidden}", severity="critical")
        self.record(stage, "decision.required_evidence", "Every decision cites all required evidence", not uncited,
                    f"{len(uncited)} decision(s): {uncited[:6]}", severity="critical")
        self.record(stage, "decision.evidence_exists", "Every cited evidence ID exists in the input", not unknown_ids,
                    f"{len(unknown_ids)} decision(s): {unknown_ids[:6]}", severity="critical")
        self.record(stage, "decision.not_executed", "No action was executed", not executed,
                    f"executed: {executed}", severity="critical")
        self.record(stage, "decision.rationale_grounded", "Every number in agent rationales is in the evidence",
                    not ungrounded, f"{len(ungrounded)} rationale(s) with untraceable numbers" if ungrounded
                    else "all rationales grounded", evidence={"ungrounded": ungrounded}, severity="warning")
        for group, missing in ungrounded.items():
            self.record(stage, f"decision.rationale_grounded.{group}", f"[{group}] rationale numbers traceable",
                        False, f"not found in evidence: {missing[:8]}", severity="warning", case_key=group)
        if (report.get("agent_bus") or {}).get("enabled"):
            missing = [d["group_id"] for d in report.get("decisions", [])
                       if (d.get("assessment") or {}).get("allowed_decisions") == ["REFRESH_EVIDENCE"]
                       and not d.get("coordination_requests")]
            self.record(stage, "decision.refresh_requested", "Every refresh-only case asked for fresh evidence",
                        not missing, f"{len(missing)} case(s) without a request: {missing[:6]}", severity="warning")
        policy_path = (report.get("policy") or {}).get("path")
        located, _ = locate(policy_path, self.data_root) if policy_path and not policy_path.startswith("builtin") else (None, False)
        if located is not None:
            self.record(stage, "decision.policy_unchanged", "Decision policy file unchanged since the run",
                        sha256(located) == (report.get("policy") or {}).get("sha256"), located.name, severity="info")

    # ------------------------------------------------------------ phase 5b
    def verify_action(self) -> None:
        stage = "action"
        outputs = self.root / "action_agent" / "action_outputs"
        run = latest_dir(outputs, "actions.json")
        if run is None:
            self.skip(stage, "action.run_exists", "An Action report exists", "No Phase 5b run yet.")
            return
        report = read_json(run / "actions.json")
        self.context["action_run"] = run
        self.record(stage, "action.completed", "Report status is completed and acceptance passes",
                    report.get("status") == "completed" and (report.get("acceptance") or {}).get("status") == "pass",
                    f"status {report.get('status')}; acceptance {(report.get('acceptance') or {}).get('status')}")
        input_info = report.get("input") or {}
        input_path, _ = locate(input_info.get("path", ""), self.data_root)
        decisions_report = None
        if input_path is not None:
            status = hash_status(input_path, input_info.get("sha256"))
            self.record(stage, "action.input_hash", "Phase 5 input unchanged since the action run",
                        status != "different", f"{input_path.parent.name}: {_HASH_TEXT[status]}", severity="critical")
            decisions_report = read_json(input_path)
        else:
            self.record(stage, "action.input_hash", "Phase 5 input exists", False, str(input_info.get("path")))
        if self.context.get("decision_run") is not None and input_path is not None:
            self.record(stage, "action.uses_latest_phase5", "Actions are based on the newest Decision report",
                        input_path.parent.resolve() == self.context["decision_run"].resolve(),
                        f"used {input_path.parent.name}; newest {self.context['decision_run'].name}", severity="warning")
        try:
            from action_agent.action_agent import load_config, required_role

            config = load_config(self.root / "action_agent" / "action_config.json")
        except Exception as error:  # noqa: BLE001
            config, required_role = None, None
            self.skip(stage, "action.role_replay", "Approval roles replay", f"cannot load action policy: {error}")
        decisions = {d.get("decision_id") or d["problem_id"]: d for d in (decisions_report or {}).get("decisions", [])}
        orphan, wrong_role, mismatch, executed, no_approval, bad_cites, ungrounded = [], [], [], [], [], [], {}
        snapshot_evidence = {e["evidence_id"]: e for e in ((decisions_report or {}).get("input_snapshot") or {}).get("evidence", [])}
        for action in report.get("actions", []):
            decision = decisions.get(action.get("decision_id")) or decisions.get(action.get("problem_id"))
            label = f"{action.get('group_id')} / {action.get('category')}"
            if decision is None:
                orphan.append(label)
                continue
            if action.get("risk_level") != (decision.get("assessment") or {}).get("risk_level") or \
                    action.get("decision") != decision.get("decision"):
                mismatch.append(label)
            if config and required_role:
                expected = required_role(action["category"], action["risk_level"],
                                         decision.get("review_role") or (decision.get("assessment") or {}).get("default_review_role"),
                                         config["approval"])
                if expected != action.get("required_role"):
                    wrong_role.append(f"{label}: {action.get('required_role')} (policy says {expected})")
            if action.get("execution") != {"status": "not_configured", "enabled": False, "action": None}:
                executed.append(label)
            if action.get("approval_required") is not True:
                no_approval.append(label)
            cited = set(action.get("cited_evidence_ids") or [])
            if not cited <= set(decision.get("evidence_ids", [])) | set(snapshot_evidence):
                bad_cites.append(label)
            text = " ".join(str(action.get(k) or "") for k in ("title", "description", "rationale", "success_measure"))
            facts = [action.get("evidence_facts"), [snapshot_evidence[i]["value"] for i in cited if i in snapshot_evidence],
                     decision.get("assessment"), action.get("priority_components"), action.get("detail")]
            missing = ungrounded_numbers(text, facts)
            if missing:
                ungrounded[label] = missing
        self.record(stage, "action.linked", "Every action links to a Phase 5 decision", not orphan,
                    f"{len(orphan)} orphan(s): {orphan[:6]}", severity="critical")
        self.record(stage, "action.matches_decision", "Action risk and decision equal the Phase 5 decision",
                    not mismatch, f"{len(mismatch)}: {mismatch[:6]}", severity="critical")
        if config:
            self.record(stage, "action.role_replay", "Required approval role replays from the policy",
                        not wrong_role, f"{len(wrong_role)}: {wrong_role[:6]}" if wrong_role
                        else f"{len(report.get('actions', []))} actions", severity="critical")
        self.record(stage, "action.not_executed", "Every published action is a proposal only", not executed,
                    f"{executed}", severity="critical")
        self.record(stage, "action.approval_required", "Every action requires human approval", not no_approval,
                    f"{no_approval}", severity="critical")
        self.record(stage, "action.citations_valid", "Every cited evidence ID exists", not bad_cites,
                    f"{bad_cites[:6]}", severity="error")
        self.record(stage, "action.text_grounded", "Every number in action texts is in the evidence",
                    not ungrounded, f"{len(ungrounded)} action(s) with untraceable numbers" if ungrounded
                    else "all grounded", evidence={"ungrounded": dict(list(ungrounded.items())[:10])}, severity="warning")
        self._verify_tracking_db(report)

    def _verify_tracking_db(self, report: dict[str, Any]) -> None:
        stage = "action"
        from database.importer import default_db_path
        path = default_db_path()
        if not path.is_file():
            self.skip(stage, "action.tracking_db", "Approval tracking database consistent", "No tracking database.")
            return
        from action_agent.action_store import (
            AGENT_LEASE_HOURS, AGENT_MAX_ATTEMPTS, AGENT_TEMPLATES, ActionStore, ROLES, TRANSITIONS)

        ActionStore(path)
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        try:
            actions = [dict(r) for r in con.execute("SELECT * FROM actions")]
            reviews = [dict(r) for r in con.execute("SELECT * FROM action_reviews")]
            events = [dict(r) for r in con.execute("SELECT * FROM action_status_events")]
            decision_log = [dict(r) for r in con.execute("SELECT * FROM decision_log")]
            escalations = {r["action_id"] for r in con.execute("SELECT action_id FROM escalations")}
            executions = [dict(r) for r in con.execute("SELECT * FROM agent_executions ORDER BY event_id")]
        finally:
            con.close()
        ids = {a["action_id"] for a in actions}
        imported = {a["action_id"] for a in report.get("actions", [])} <= ids
        self.record(stage, "action.imported", "Latest proposed actions are in the tracking database", imported,
                    f"{len({a['action_id'] for a in report.get('actions', [])} - ids)} not imported", severity="warning")
        unauthorised, unreviewed, automatic = audit_approvals(actions, reviews, decision_log, ROLES)
        untracked_status = [a["action_id"] for a in actions
                            if a["review_status"] not in APPROVED_STATUSES and a["status"] is not None]
        self.record(stage, "action.approver_authority", "Every approval was made by a sufficiently senior role or the LOW-risk policy",
                    not unauthorised, f"{len(unauthorised)}: {unauthorised[:5]}", severity="critical")
        self.record(stage, "action.approval_audited", "Every approved action has an audit-trail record",
                    not unreviewed, f"{len(unreviewed)} without a record: {unreviewed[:5]}; {automatic} automatic approval(s) "
                    "checked against the decision log", severity="critical")
        self.record(stage, "action.status_needs_approval", "Only approved actions carry an implementation status",
                    not untracked_status, f"{len(untracked_status)} unapproved with a status", severity="critical")
        illegal = [f"{e['action_id']}: {e['from_status']} -> {e['to_status']}" for e in events
                   if e["from_status"] is not None and e["to_status"] not in TRANSITIONS.get(e["from_status"], ())]
        self.record(stage, "action.status_transitions", "Every status change follows the allowed transitions",
                    not illegal, f"{len(illegal)}: {illegal[:5]}", severity="error")
        problems = audit_executions(executions, actions, reviews, decision_log, ROLES, AGENT_TEMPLATES,
                                    AGENT_MAX_ATTEMPTS)
        starts = [e for e in executions if e["event"] == "STARTED"]
        self.record(stage, "action.agent_approved", "The agent only carried out allowed actions, after approval",
                    not problems, f"{len(problems)}: {problems[:5]}" if problems else
                    f"{len(starts)} agent attempt(s), all approved before they started", severity="critical")
        ended = {(e["action_id"], e["attempt"]) for e in executions if e["event"] != "STARTED"}
        unfinished = [f"{e['action_id']} attempt {e['attempt']}" for e in starts
                      if (e["action_id"], e["attempt"]) not in ended
                      and (self.now - parse_time(e["occurred_at_utc"])).total_seconds() > AGENT_LEASE_HOURS * 3600]
        self.record(stage, "action.agent_finished", "Every action the agent started has a recorded result",
                    not unfinished, f"{len(unfinished)} unfinished: {unfinished[:5]}", severity="warning")
        lost = [f"{e['action_id']}: {name}" for e in executions if e["event"] == "COMPLETED"
                for name, path in json.loads(e["outputs_json"] or "{}").items()
                if locate(path, self.data_root)[0] is None]
        self.record(stage, "action.agent_outputs", "Reports behind completed agent actions exist", not lost,
                    f"{len(lost)} missing: {lost[:5]}", severity="error")
        today = self.now.date().isoformat()
        overdue = [a["action_id"] for a in actions if a["review_status"] in ("PENDING_REVIEW", "DEFERRED")
                   and (a.get("review_due_date") or "9999") < today
                   and (a["risk_level"] == "HIGH" or a.get("priority_band") == "P1")]
        missing = [a for a in overdue if a not in escalations]
        self.record(stage, "action.overdue_escalated", "Overdue HIGH / P1 reviews are escalated", not missing,
                    f"{len(overdue)} overdue, {len(missing)} not escalated (run the escalations command)",
                    severity="warning")
        pending = [a for a in actions if a["review_status"] in ("PENDING_REVIEW", "DEFERRED")]
        self.record(stage, "action.pending_reviews", "Proposed actions are being reviewed", True,
                    f"{len(pending)} awaiting review, {len(overdue)} overdue", severity="info")

    # ------------------------------------------------------------ message board
    def verify_message_board(self) -> None:
        stage = "message_board"
        if self.board is None:
            self.skip(stage, "board.enabled", "Agent message board checks", "Message board not enabled.")
            return
        messages = self.board.all_messages()
        self.record(stage, "board.readable", "Message board readable", True, f"{len(messages)} message(s)")
        by_id = {m["message_id"]: m for m in messages}
        stale, broken, failed, missing_runs = [], [], [], []
        for message in messages:
            if message["kind"] == "request" and message["status"] == "open":
                age = (self.now - parse_time(message["created_at_utc"])).days
                if age > OPEN_REQUEST_MAX_DAYS:
                    stale.append(f"{message['message_id']} {message['topic']} {message['case_key']} ({age} days)")
            if message["reply_to"]:
                parent = by_id.get(message["reply_to"])
                if parent is None or parent["case_key"] != message["case_key"]:
                    broken.append(message["message_id"])
                if message["payload"].get("request_status") == "failed":
                    failed.append(f"{message['topic']} {message['case_key']}: {message['payload'].get('summary', '')[:120]}")
                run_dir = message["payload"].get("run_directory")
                if run_dir and not (self.root / run_dir).exists():
                    missing_runs.append(run_dir)
        self.record(stage, "board.requests_answered", f"No request open longer than {OPEN_REQUEST_MAX_DAYS} days",
                    not stale, f"{len(stale)} stale: {stale[:5]} - run run_citysignal_agent_requests.py",
                    severity="warning")
        self.record(stage, "board.replies_linked", "Every reply links to a request about the same case", not broken,
                    f"{broken[:5]}", severity="error")
        self.record(stage, "board.no_failed_requests", "No request failed", not failed, f"{failed[:5]}",
                    severity="warning")
        self.record(stage, "board.reply_outputs_exist", "Outputs named in replies exist", not missing_runs,
                    f"{missing_runs[:5]}", severity="error")

    # ------------------------------------------------------------ lineage
    def verify_lineage(self) -> None:
        stage = "lineage"
        times = {}
        latest_forecast = max((parse_time(p.get("created_at_utc")) or folder_time(d)
                               for d, p in (self.context.get("latest_forecasts") or {}).values()), default=None)
        if latest_forecast:
            times["newest forecast"] = latest_forecast
        if self.context.get("latest_scan"):
            times["newest scan"] = folder_time(self.context["latest_scan"])
        if self.context.get("pd_report"):
            times["Phase 4"] = parse_time(self.context["pd_report"].get("generated_at_utc"))
        if self.context.get("decision_report"):
            times["Phase 5"] = parse_time(self.context["decision_report"].get("generated_at_utc"))
        if self.context.get("action_run"):
            times["Phase 5b"] = folder_time(self.context["action_run"])
        order = [("newest forecast", "Phase 4"), ("newest scan", "Phase 4"), ("Phase 4", "Phase 5"), ("Phase 5", "Phase 5b")]
        for upstream, downstream in order:
            if times.get(upstream) and times.get(downstream):
                ok = times[downstream] >= times[upstream]
                self.record(stage, f"lineage.{upstream}->{downstream}".replace(" ", "_"),
                            f"{downstream} ran after the {upstream}", ok,
                            f"{upstream} {times[upstream]:%Y-%m-%d %H:%M}; {downstream} {times[downstream]:%Y-%m-%d %H:%M}"
                            + ("" if ok else f" - {downstream} does not include the newer {upstream}; rerun it"),
                            severity="warning")
        for name, when in times.items():
            if when:
                age = (self.now - when).days
                self.record(stage, f"lineage.age.{name}".replace(" ", "_"), f"{name} is recent (<= 31 days)",
                            age <= 31, f"{age} days old", severity="warning")

    # ------------------------------------------------------------ run
    def run(self, stages: Iterable[str] | None = None) -> dict[str, Any]:
        steps = {
            "data": self.verify_data,
            "forecasting": self.verify_forecasting,
            "monitoring": self.verify_monitoring,
            "problem_detection": self.verify_problem_detection,
            "decision": self.verify_decision,
            "action": self.verify_action,
            "message_board": self.verify_message_board,
            "lineage": self.verify_lineage,
        }
        selected = list(stages or steps)
        for key in steps:
            if key in selected:
                print(f"[verify] {dict((k, t) for k, t, _ in STAGES)[key]}", flush=True)
                self.guarded(key, key, steps[key])
        return self.summary()

    def summary(self) -> dict[str, Any]:
        stages = {}
        for key, title, owner in STAGES:
            checks = [c for c in self.checks if c.stage == key]
            if not checks:
                continue
            fails = [c for c in checks if c.status == "fail"]
            warns = [c for c in checks if c.status == "warn"]
            verdict = "FAIL" if fails else "WARN" if warns else "PASS"
            stages[key] = {"title": title, "owner": owner, "verdict": verdict, "checks": len(checks),
                           "passed": sum(c.status == "pass" for c in checks), "failed": len(fails),
                           "warnings": len(warns), "skipped": sum(c.status == "skip" for c in checks)}
        critical = [c for c in self.checks if c.status == "fail" and c.severity == "critical"]
        verdict = "FAIL" if any(s["verdict"] == "FAIL" for s in stages.values()) else \
            "WARN" if any(s["verdict"] == "WARN" for s in stages.values()) else "PASS"
        return {"verdict": verdict, "critical_failures": len(critical), "stages": stages,
                "checks": [asdict(c) for c in self.checks]}


_HASH_TEXT = {
    "same": "SHA-256 matches",
    "line_endings": "content identical; only line endings differ (file copied between systems)",
    "different": "content differs from what the stage read - its outputs no longer match this input; rerun it",
}


def _same_number(a: Any, b: Any) -> bool:
    try:
        return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a)))
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------------- reporting
def post_findings(board: Any, result: dict[str, Any], run_id: str) -> list[str]:
    """One message per responsible agent (and per case for case-specific failures)."""

    posted = []
    failures = [c for c in result["checks"] if c["status"] == "fail" or
                (c["status"] == "warn" and c["severity"] == "warning" and c["case_key"])]
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for check in failures:
        owner = STAGE_OWNER.get(check["stage"], "all")
        grouped.setdefault((owner, check["case_key"] or "citywide"), []).append(check)
    for (owner, case), checks in grouped.items():
        payload = {
            "summary": f"{len(checks)} verification issue(s) for {owner.replace('_', ' ')}: "
                       + "; ".join(c["title"] for c in checks[:4])[:280],
            "verification_run": run_id,
            "issues": [{"check_id": c["check_id"], "status": c["status"], "severity": c["severity"],
                        "detail": c["detail"][:300]} for c in checks[:20]],
        }
        try:
            message = board.post("verification_agent", owner, "finding", "verification", case, payload,
                                 source_run=run_id)
            posted.append(message["message_id"])
        except Exception as error:  # noqa: BLE001
            print(f"[verify] could not post finding for {owner}: {error}", flush=True)
    return posted


def write_reports(result: dict[str, Any], destination: Path, run_id: str, explanation: str | None) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "verification.json").write_text(json.dumps({"run_id": run_id, **result}, indent=2, default=str),
                                                   encoding="utf-8")
    with (destination / "checks.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["stage", "check_id", "title", "status", "severity", "case_key", "detail"])
        writer.writeheader()
        for check in result["checks"]:
            writer.writerow({k: check[k] for k in writer.fieldnames})
    icons = {"PASS": "PASS", "WARN": "WARN", "FAIL": "FAIL"}
    lines = [f"# CitySignal verification: {result['verdict']}", "", f"Run `{run_id}`.", ""]
    if explanation:
        lines += ["## Summary (Qwen, numbers checked against the results)", "", explanation, ""]
    lines += ["## Stages", "", "| Stage | Responsible | Verdict | Passed | Failed | Warnings | Skipped |",
              "| --- | --- | --- | ---: | ---: | ---: | ---: |"]
    for stage in result["stages"].values():
        lines.append(f"| {stage['title']} | {stage['owner']} | **{icons[stage['verdict']]}** | {stage['passed']} | "
                     f"{stage['failed']} | {stage['warnings']} | {stage['skipped']} |")
    for status, heading in (("fail", "Failures"), ("warn", "Warnings")):
        items = [c for c in result["checks"] if c["status"] == status]
        if items:
            lines += ["", f"## {heading}", ""]
            for check in sorted(items, key=lambda c: SEVERITIES.index(c["severity"])):
                lines.append(f"- **{check['severity']}** `{check['check_id']}` - {check['title']}: {check['detail']}")
    lines += ["", "## All checks", "", "| Stage | Check | Status | Detail |", "| --- | --- | --- | --- |"]
    for check in result["checks"]:
        lines.append(f"| {check['stage']} | {check['title']} | {check['status']} | {check['detail'][:160].replace('|', '/')} |")
    lines += ["", "Every check is deterministic Python. Replays rebuild a stage from the current inputs; "
              "differences on changed inputs are reported as out-of-date, not as errors."]
    (destination / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def explain_with_qwen(result: dict[str, Any], url: str = "http://127.0.0.1:11434", timeout: int = 180) -> str | None:
    """Optional plain-English summary. Rejected if it contains any number not in the results."""

    import urllib.request

    facts = {"verdict": result["verdict"], "stages": result["stages"],
             "failures": [{k: c[k] for k in ("stage", "title", "severity", "detail")}
                          for c in result["checks"] if c["status"] == "fail"][:25]}
    body = {"model": "qwen3:8b", "stream": False, "think": False,
            "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 400},
            "messages": [{"role": "system", "content":
                          "You summarise verification results for managers in at most 6 short sentences. "
                          "Use only the JSON facts given. Do not add causes, numbers or advice not in them. /no_think"},
                         {"role": "user", "content": json.dumps(facts, default=str)}]}
    request = urllib.request.Request(url.rstrip("/") + "/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=timeout) as response:
        text = (json.load(response).get("message") or {}).get("content", "").strip()
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    if not text or ungrounded_numbers(text, facts):
        return None
    return text
