"""Qwen-driven review of trends and anomalies, separate from forecasting.

The local Ollama model (same model and settings as the forecasting agent) calls
two independent deterministic modules, ml.trend_detection and
ml.anomaly_detection, inspects flagged groups month by month, and writes
manager-facing explanations. It cannot change classifications or numbers:
`finish` validates every finding against the scans, and the saved report takes
all figures from the scans rather than from the model's text.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from ml import anomaly_detection, trend_detection
from ml.forecast_agent import AGENT_MODEL, ensure_agent_available
from ml.forecast_service import OUTPUT_DIR, _output_id, _write_json
from ml.forecast_store import utc_now
from ml.forecast_tool_agent import run_ollama_tool_loop
from ml.monitoring_metrics import METRICS, describe, group_detail


MONITORING_DIR = OUTPUT_DIR / "trends_anomalies"
MODULES = {"trend": trend_detection, "anomaly": anomaly_detection}
MAX_CHARTS = 12
# Kept small so the final response fits a CPU-bound local model's time limit.
MAX_EXPLAINED = 6

TOOLS = [
    {
        "type": "function",
        "name": "scan_trends",
        "description": (
            "Trend detection: sustained or gradual changes over several months (sustained "
            "increases/decreases in requests, worsening resolution times, declining "
            "satisfaction). Returns flagged groups per metric with measured numbers."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "scan_anomalies",
        "description": (
            "Anomaly detection: a single latest month far outside its baseline after normal "
            "months (request spikes/drops, unusually long resolution times, sudden "
            "satisfaction drops). Returns flagged groups per metric with measured numbers."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "inspect_group",
        "description": "Monthly history (15 months) for one metric and group, with baseline, response counts, and z-scores.",
        "parameters": {
            "type": "object",
            "properties": {
                "metric": {"type": "string", "enum": list(METRICS)},
                "group_id": {"type": "string"},
            },
            "required": ["metric", "group_id"],
        },
    },
    {
        "type": "function",
        "name": "add_finding",
        "description": (
            "Record one manager explanation for a flagged trend or anomaly (call once per "
            "finding, at most 6 in total). Related groups of the same metric may share one "
            "explanation. Classifications come from the scans and cannot be changed."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "analysis": {"type": "string", "enum": ["trend", "anomaly"]},
                "metric": {"type": "string", "enum": list(METRICS)},
                "group_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "One or more flagged group_ids for this metric that share this explanation.",
                },
                "explanation": {
                    "type": "string",
                    "description": "Two or three short sentences for a manager, quoting measured numbers.",
                },
                "suggested_follow_up": {"type": "string"},
            },
            "required": ["analysis", "metric", "group_ids", "explanation"],
        },
    },
    {
        "type": "function",
        "name": "finish",
        "description": (
            "Submit the overall summary once, after recording findings with add_finding. "
            "Every flagged group is listed in the report automatically with its numbers."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "overall_summary": {
                    "type": "string",
                    "description": "Three to five sentences on the most important trends and anomalies.",
                },
            },
            "required": ["overall_summary"],
        },
    },
]


def _prompt(metrics: tuple[str, ...], analyses: tuple[str, ...]) -> str:
    metric_lines = "\n".join(f"- {METRICS[m].key}: {METRICS[m].label} ({METRICS[m].priority} priority)" for m in metrics)
    return f"""You are CitySignal's service-monitoring analyst. Review these metrics:
{metric_lines}

There are two separate analyses. Trends are persistent changes over several months (sustained rises or falls, worsening delays, gradual satisfaction decline). Anomalies are a single unusual month after normal months (spikes, drops, unusually long resolution times, sudden satisfaction drops). Keep them separate: a sustained trend is something to plan for; a one-month anomaly should be confirmed next month before acting.

Work only through the tools and never invent numbers, groups, or classifications.
1. Call {' and '.join('scan_trends' if a == 'trend' else 'scan_anomalies' for a in analyses)}.
2. Use inspect_group on at most 3 of the most important flagged groups (Essential priority first, then the largest or most unusual).
3. Every flagged group is already listed in the report with its numbers, so explain only the most important findings: call add_finding once per finding, at most 6 in total, grouping related ones of the same metric (for example the same complaint type in several boroughs) under one explanation. Prefer findings listed under "required".
4. Call finish with a three-to-five-sentence overall summary.

Metric guidance:
- Request volume is seasonal; results already compare each month with the same month last year scaled by normal growth. If growth is negative but above expectation, say a decline slowed or reversed.
- Resolution time: only worsening is flagged; mention that the newest two months are excluded because many of those requests are still open.
- Resolution and customer satisfaction come only from residents who completed a survey. Always mention the number of responses. If a result carries a sample caution, say the change may reflect who responded rather than a real shift. Customer satisfaction is citywide only and its survey data may end earlier than the other data; say so.

Write for a non-technical manager: two or three short sentences per finding, quote the measured numbers, suggest a concrete follow-up, and do not claim causes the data does not show. Quote each number with the label it has in "measured": "vs same months last year" and "vs seasonal expectation" are different figures; never present one as the other.
"""


def _compact(module, row: dict[str, Any]) -> dict[str, Any]:
    out = {"group_id": row["group_id"], "classification": row["classification"], "measured": row.get("measured")}
    if row.get("sample_caution"):
        out["sample_caution"] = row["sample_caution"]
    return out


def _scan_payload(module, scan: dict[str, Any], metrics: tuple[str, ...]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for metric in metrics:
        rows = [r for r in scan["rows"] if r["metric"] == metric]
        flagged = [r for r in rows if module.flagged(r)]
        present = {r["classification"] for r in flagged}
        payload[metric] = {
            "label": METRICS[metric].label,
            "priority": METRICS[metric].priority,
            "notes": list(METRICS[metric].notes),
            # Only the meanings that occur, to keep the local model's context small.
            "classification_meanings": {k: v for k, v in module.RULES[metric]["meanings"].items() if k in present},
            "required": [_compact(module, r) for r in flagged if module.required(r)],
            "optional": [_compact(module, r) for r in flagged if not module.required(r)],
            "groups_checked": len(rows),
            "not_assessed": sum(r["classification"] in ("small_sample", "insufficient_history") for r in rows),
        }
    return payload


def _make_tools(metrics: tuple[str, ...], analyses: tuple[str, ...], state: dict[str, Any]):
    def scanner(analysis: str):
        def run(_: dict[str, Any]) -> dict[str, Any]:
            if analysis not in analyses:
                raise ValueError(f"The {analysis} analysis was not requested for this run.")
            if state["scans"].get(analysis) is None:
                state["scans"][analysis] = MODULES[analysis].scan(metrics)
            return {"analysis": analysis, "metrics": _scan_payload(MODULES[analysis], state["scans"][analysis], metrics)}
        return run

    def inspect_group(arguments: dict[str, Any]) -> dict[str, Any]:
        metric, gid = arguments.get("metric"), arguments.get("group_id")
        scans = [s for s in state["scans"].values() if s]
        if not scans:
            raise RuntimeError("Run a scan first.")
        profile = next((s["profiles"].get((metric, gid)) for s in scans if (metric, gid) in s["profiles"]), None)
        if profile is None:
            known = [g for (m, g) in scans[0]["profiles"] if m == metric][:5]
            raise ValueError(f"Unknown metric/group {metric!r}/{gid!r}. Examples for this metric: {known}.")
        # 15 months shows the latest three next to the same months a year earlier
        # while keeping the conversation inside the local model's context window.
        return {"metric": metric, "group_id": gid, "months": group_detail(METRICS[metric], profile, months=15)}

    def add_finding(arguments: dict[str, Any]) -> dict[str, Any]:
        # One short finding per call keeps each local-model response quick.
        analysis = arguments.get("analysis")
        if analysis not in MODULES:
            raise ValueError("analysis must be 'trend' or 'anomaly'.")
        module, scan = MODULES[analysis], state["scans"].get(analysis)
        if scan is None:
            raise RuntimeError(f"Call {'scan_trends' if analysis == 'trend' else 'scan_anomalies'} first.")
        if sum(len(v) for v in state["explained"].values()) >= MAX_EXPLAINED:
            raise ValueError(
                f"Already {MAX_EXPLAINED} findings recorded; every flagged group is listed in the "
                "report anyway. Call finish with the overall summary."
            )
        metric, ids = arguments.get("metric"), arguments.get("group_ids")
        if isinstance(ids, str):
            ids = [ids]
        if metric not in metrics or not isinstance(ids, list) or not ids:
            raise ValueError(f"Give a metric from {list(metrics)} and a list of group_ids.")
        rows = {(r["metric"], r["group_id"]): r for r in scan["rows"]}
        for gid in ids:
            row = rows.get((metric, gid))
            if row is None or not module.flagged(row):
                raise ValueError(
                    f"{gid!r} is not a flagged {analysis} for {metric}; use group_ids listed under that "
                    f"metric by scan_{'trends' if analysis == 'trend' else 'anomalies'}."
                )
        explanation = arguments.get("explanation")
        if not isinstance(explanation, str) or not explanation.strip():
            raise ValueError(f"Add an explanation for {metric}: {ids}.")
        state["explained"][analysis].append({
            "metric": metric, "group_ids": ids, "explanation": explanation.strip(),
            "suggested_follow_up": str(arguments.get("suggested_follow_up") or "").strip(),
        })
        recorded = sum(len(v) for v in state["explained"].values())
        return {"status": "recorded", "findings_recorded": recorded, "remaining": MAX_EXPLAINED - recorded}

    def finish(arguments: dict[str, Any]) -> dict[str, Any]:
        for analysis in analyses:
            if state["scans"].get(analysis) is None:
                raise RuntimeError(f"Call {'scan_trends' if analysis == 'trend' else 'scan_anomalies'} before finishing.")
        summary = arguments.get("overall_summary")
        if not isinstance(summary, str) or not summary.strip():
            raise ValueError("Provide an overall_summary for the manager.")
        state["finish"] = {**state["explained"], "overall_summary": summary.strip()}
        return {"status": "report accepted",
                "trend_findings": len(state["explained"]["trend"]),
                "anomaly_findings": len(state["explained"]["anomaly"])}

    return {"scan_trends": scanner("trend"), "scan_anomalies": scanner("anomaly"),
            "inspect_group": inspect_group, "add_finding": add_finding, "finish": finish}


def _chart(spec, gid: str, profile: pd.DataFrame, row: dict[str, Any], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    recent = profile.iloc[-24:]
    figure, axis = plt.subplots(figsize=(10, 4.5))
    scale = 100 if spec.method == "proportion" else 1
    axis.plot(recent.index, recent["value"] * scale, marker="o", label=spec.label)
    if "expected" in recent:
        axis.plot(recent.index, recent["expected"] * scale, linestyle="--", color="#d97706", label="Seasonal expectation")
    if "baseline" in recent:
        axis.plot(recent.index, recent["baseline"] * scale, linestyle="--", color="#d97706", label="12-month baseline")
    marked = recent.index[-1:] if row["analysis"] == "anomaly" else recent.index[-3:]
    axis.scatter(marked, recent.loc[marked, "value"] * scale, s=120, facecolors="none", edgecolors="#dc2626",
                 linewidths=2, label=row["classification"].replace("_", " "), zorder=5)
    axis.set_ylabel(spec.label + (" (% satisfied)" if spec.method == "proportion" else ""))
    if spec.method in ("proportion", "mean_score"):
        # Track the number of survey responses alongside the score.
        responses = axis.twinx()
        responses.bar(recent.index, recent["count"], width=20, alpha=0.2, color="#6b7280", label="Survey responses")
        responses.set_ylabel("Survey responses")
    axis.set_title(f"{spec.label}: {gid} - {row['classification'].replace('_', ' ')}")
    axis.grid(True, alpha=0.25)
    axis.legend(loc="upper left")
    figure.tight_layout()
    figure.savefig(path, dpi=140)
    plt.close(figure)


def run_trend_anomaly_detection(
    *,
    metrics: tuple[str, ...] = tuple(METRICS),
    analyses: tuple[str, ...] = ("trend", "anomaly"),
    use_agent: bool = True,
) -> dict[str, Any]:
    """Run the requested analyses, have Qwen review them, and save one report."""

    unknown = set(metrics) - set(METRICS)
    if unknown:
        raise ValueError(f"Unknown metric(s): {sorted(unknown)}; choose from {list(METRICS)}.")
    run_id = _output_id("trends-anomalies", "-".join(analyses))
    run_dir = MONITORING_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    state: dict[str, Any] = {"scans": {}, "explained": {"trend": [], "anomaly": []}, "finish": None}
    tools = _make_tools(metrics, analyses, state)
    agent_info: dict[str, Any] = {"used": use_agent}
    if use_agent:
        ensure_agent_available(AGENT_MODEL)
        progress_path = run_dir / "agent_progress.jsonl"

        def record(message: str) -> None:
            with progress_path.open("a", encoding="utf-8") as file:
                json.dump({"timestamp": utc_now(), "message": message}, file, ensure_ascii=False)
                file.write("\n")

        session = run_ollama_tool_loop(
            user_request="Review service trends and anomalies.",
            model=AGENT_MODEL,
            tool_handlers=tools,
            progress_callback=record,
            system_prompt=_prompt(metrics, analyses),
            tools=TOOLS,
        )
        agent_info |= {"model": AGENT_MODEL, "tool_calls": session["tool_calls"],
                       "tool_trace": session["tool_trace"], "session_id": session["interaction_id"]}
    else:
        for analysis in analyses:
            tools["scan_trends" if analysis == "trend" else "scan_anomalies"]({})

    finished = state["finish"] or {}
    lines = [
        "CitySignal trends and anomalies",
        "Summary: " + (finished.get("overall_summary") or "Deterministic scan only; the LLM agent was not used."),
    ]
    if finished:
        lines.append(
            "Note: the summary and 'Analyst' notes are written by the local LLM; the indented "
            "measured lines are computed directly from the data and are the authoritative figures."
        )
    report: dict[str, Any] = {}
    charts = 0
    for analysis in analyses:
        module, scan = MODULES[analysis], state["scans"][analysis]
        rows = {(r["metric"], r["group_id"]): r for r in scan["rows"]}
        explained = {(f["metric"], gid): f for f in finished.get(analysis, []) for gid in f["group_ids"]}
        title = "TRENDS (sustained or gradual changes)" if analysis == "trend" else "ANOMALIES (one unusual month)"
        lines += ["", "=" * 70, title, "=" * 70]
        entries = []
        for metric in metrics:
            spec = METRICS[metric]
            flagged = [r for (m, _), r in rows.items() if m == metric and module.flagged(r)]
            lines += ["", f"{spec.label} [{spec.priority}]" + (f" - note: {' '.join(spec.notes)}" if spec.notes else "")]
            if not flagged:
                lines.append("  No flagged groups.")
                city = rows.get((metric, "citywide"))
                if city and city["classification"] not in ("small_sample", "insufficient_history"):
                    try:
                        lines.append("  Citywide status: " + describe(spec, city))
                    except (KeyError, TypeError, ValueError):
                        pass
            shown = set()
            for row in flagged:
                finding = explained.get((metric, row["group_id"]))
                entry = {"metric": metric, "group_id": row["group_id"], "classification": row["classification"],
                         "meaning": module.RULES[metric]["meanings"][row["classification"]],
                         "measured": row["measured"], "sample_caution": row.get("sample_caution")}
                lines += [f"  [{row['classification'].replace('_', ' ')}] {row['group_id']}", "    " + row["measured"]]
                if finding and id(finding) not in shown:
                    shown.add(id(finding))
                    entry |= {"explanation": finding["explanation"], "suggested_follow_up": finding["suggested_follow_up"]}
                    lines.append("    Analyst: " + finding["explanation"])
                    if finding["suggested_follow_up"]:
                        lines.append("    Follow-up: " + finding["suggested_follow_up"])
                if charts < MAX_CHARTS:
                    path = run_dir / f"{analysis}_{charts + 1:02d}_{metric}.png"
                    _chart(spec, row["group_id"], scan["profiles"][(metric, row["group_id"])], row, path)
                    entry["chart"] = str(path)
                    charts += 1
                entries.append(entry)
        report[analysis] = entries
        pd.DataFrame(scan["rows"]).drop(columns=["measured"], errors="ignore").to_csv(
            run_dir / f"{analysis}_scan.csv", index=False)
    summary = "\n".join(lines)
    (run_dir / "summary.txt").write_text(summary, encoding="utf-8")
    result = {
        "run_id": run_id,
        "output_directory": str(run_dir),
        "metrics": list(metrics),
        "analyses": list(analyses),
        "findings": report,
        "rules": {a: {m: MODULES[a].RULES[m] for m in metrics} for a in analyses},
        "agent": agent_info,
        "summary": summary,
    }
    _write_json(run_dir / "findings.json", result)
    return result
