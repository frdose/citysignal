"""CitySignal Stage 3 - ML Monitoring page.

Shows the latest persisted ML outputs only: model selection, forecasts,
projected trends, anomaly screening and model health. Agent decisions and
management actions belong to the later workflow stages and are not shown here.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path
from typing import Any

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

import ml_monitoring as mlm
import ml_scheduler


PROJECT_ROOT = Path(__file__).resolve().parents[1]
_ACTIVE_ML_JOB: dict[str, Any] | None = None

NAVY = "#152B4A"
BLUE = "#2457A7"
GOLD = "#E6AE36"
GREEN = "#15977A"
RED = "#D9536C"
MUTED = "#8DA2BF"

STATUS_COLORS = {"Selected": GREEN, "Rejected": MUTED, "Candidate": BLUE, "Failed": RED}
DIRECTION_COLORS = {"Rising": RED, "Falling": BLUE, "Stable": MUTED, "Unknown": MUTED}
LEVEL_LABELS = {
    "citywide": "Citywide",
    "agency": "Agency",
    "borough_analysis": "Borough",
    "borough_analysis x agency": "Agency × Borough",
}

ML_CSS = """
<style>
.ml-hero {
    position: relative;
    overflow: hidden;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 30px;
    background: linear-gradient(115deg, #142B4B 0%, #20477D 60%, #2B61A4 100%);
    border-radius: 22px;
    padding: 34px 38px;
    margin-bottom: 22px;
    border-left: 5px solid #F3C968;
    box-shadow: 0 12px 28px rgba(21,43,74,0.14);
}
.ml-hero::after {
    content: "";
    position: absolute;
    width: 280px;
    height: 280px;
    border-radius: 50%;
    border: 1px solid rgba(255,255,255,0.12);
    right: -80px;
    top: -130px;
    box-shadow: 0 0 0 44px rgba(255,255,255,0.035), 0 0 0 92px rgba(255,255,255,0.025);
    pointer-events: none;
}
.ml-hero-main { position: relative; z-index: 1; max-width: 720px; }
.ml-eyebrow {
    color: #F3C968;
    font-size: 12px;
    font-weight: 800;
    letter-spacing: 2px;
    text-transform: uppercase;
    margin-bottom: 14px;
}
.ml-hero-title {
    color: #FFFFFF;
    font-size: clamp(28px, 3vw, 40px);
    font-weight: 800;
    line-height: 1.2;
    margin-bottom: 14px;
}
.ml-hero-text { color: #E5EFFD; font-size: 15px; line-height: 1.75; margin: 0; }
.ml-hero-tags { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 20px; }
.ml-hero-tag {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 7px 13px;
    border: 1px solid rgba(255,255,255,0.19);
    border-radius: 30px;
    background: rgba(255,255,255,0.10);
    color: #F3F7FF;
    font-size: 12px;
    font-weight: 700;
}
.ml-tag-dot { width: 7px; height: 7px; border-radius: 50%; background: #F3C968; }
.ml-hero-side {
    position: relative;
    z-index: 1;
    min-width: 270px;
    background: rgba(255,255,255,0.08);
    border: 1px solid rgba(255,255,255,0.18);
    border-radius: 16px;
    padding: 16px 20px;
}
.ml-snap-title {
    display: flex;
    align-items: center;
    gap: 8px;
    color: #F3C968;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 1.5px;
    text-transform: uppercase;
    margin-bottom: 8px;
}
.ml-live-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--d, #3FD3A5); }
.ml-snap-row {
    display: flex;
    justify-content: space-between;
    gap: 16px;
    padding: 7px 0;
    color: #C9D8EE;
    font-size: 13px;
}
.ml-snap-row + .ml-snap-row { border-top: 1px solid rgba(255,255,255,0.08); }
.ml-snap-row b { color: #FFFFFF; font-weight: 800; text-align: right; }

.ml-sources {
    background: #FFFFFF;
    border: 1px solid #DCE6F3;
    border-left: 4px solid #2457A7;
    border-radius: 12px;
    padding: 12px 16px;
    color: #526782;
    font-size: 12.5px;
    line-height: 1.7;
    margin-bottom: 18px;
}
.ml-sources b { color: #152B4A; }
.ml-sources code { font-size: 11.5px; color: #2457A7; background: #F0F5FF; padding: 1px 5px; border-radius: 5px; }

.ml-section { margin: 18px 0 12px; }
.ml-section-kicker {
    color: #2457A7;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 1.6px;
    text-transform: uppercase;
}
.ml-section-title { color: #152B4A; font-size: 22px; font-weight: 800; margin: 4px 0; }
.ml-section-sub { color: #657891; font-size: 14px; line-height: 1.6; margin: 0; }

.ml-kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 14px;
    margin: 8px 0 14px;
}
.ml-kpi {
    background: linear-gradient(150deg, #FFFFFF 0%, var(--b) 100%);
    border: 1px solid #DCE6F3;
    border-top: 4px solid var(--a);
    border-radius: 17px;
    padding: 18px 18px 16px;
    box-shadow: 0 7px 20px rgba(21,43,74,0.04);
}
.ml-kpi-label { font-size: 12.5px; font-weight: 700; color: #526782; }
.ml-kpi-value {
    font-size: 26px;
    font-weight: 800;
    color: var(--a);
    line-height: 1.15;
    margin: 10px 0 6px;
    word-break: break-word;
}
.ml-kpi-note { font-size: 12px; color: #6B7E99; line-height: 1.45; }

.ml-card {
    background: #FFFFFF;
    border: 1px solid #DCE6F3;
    border-radius: 14px;
    padding: 16px 18px;
    margin: 6px 0 14px;
    color: #344861;
    font-size: 14px;
    line-height: 1.65;
}
.ml-card-title {
    color: #152B4A;
    font-size: 13px;
    font-weight: 800;
    letter-spacing: .4px;
    text-transform: uppercase;
    margin-bottom: 6px;
}
.ml-notice {
    background: #FFF8E8;
    border: 1px solid #F6E3A6;
    border-left: 5px solid #F3C968;
    border-radius: 12px;
    padding: 13px 16px;
    color: #35445B;
    margin: 8px 0 14px;
    font-size: 13.5px;
    line-height: 1.6;
}
.ml-notice.ml-bad { background: #FFF0F3; border-color: #F5C6D0; border-left-color: #D9536C; }
.ml-empty {
    background: #F7F9FD;
    border: 1px dashed #B9C8DD;
    border-radius: 14px;
    padding: 20px 22px;
    color: #526782;
    font-size: 14px;
    line-height: 1.65;
    margin: 6px 0 14px;
}
.ml-empty b { color: #152B4A; }
.ml-empty code { font-size: 12px; color: #2457A7; background: #EAF0F8; padding: 2px 6px; border-radius: 5px; }

.ml-pills { display: flex; flex-wrap: wrap; gap: 8px; margin: 4px 0 12px; }
.ml-pill {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 5px 12px;
    border-radius: 30px;
    font-size: 12px;
    font-weight: 750;
    background: #FFFFFF;
    border: 1px solid #DCE6F3;
    color: #344861;
}
.ml-pill i { width: 8px; height: 8px; border-radius: 50%; background: var(--c); display: inline-block; }

.ml-checks { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin: 8px 0 14px; }
.ml-check {
    display: flex;
    gap: 12px;
    background: #FFFFFF;
    border: 1px solid #DCE6F3;
    border-left: 4px solid var(--c);
    border-radius: 13px;
    padding: 13px 15px;
}
.ml-check-badge {
    flex: 0 0 auto;
    align-self: flex-start;
    font-size: 11px;
    font-weight: 800;
    letter-spacing: .5px;
    text-transform: uppercase;
    color: var(--c);
    background: var(--b);
    border-radius: 20px;
    padding: 3px 9px;
}
.ml-check-title { color: #152B4A; font-weight: 750; font-size: 14px; }
.ml-check-text { color: #526782; font-size: 13px; line-height: 1.55; margin-top: 2px; }

.ml-footnote {
    color: #657891;
    font-size: 12.5px;
    line-height: 1.6;
    border-top: 1px solid #DCE6F3;
    padding-top: 14px;
    margin-top: 26px;
}
.ml-footnote strong { color: #152B4A; }

@media (max-width: 900px) {
    .ml-hero { flex-direction: column; align-items: stretch; padding: 24px 20px; }
    .ml-kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .ml-checks { grid-template-columns: 1fr; }
}
</style>
"""


# ------------------------------------------------------------
# Formatting helpers
# ------------------------------------------------------------

def _num(value: Any, digits: int = 0, suffix: str = "") -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if pd.isna(number):
        return "—"
    return f"{number:,.{digits}f}{suffix}"


def _pct(value: Any, digits: int = 1, signed: bool = False) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if pd.isna(number):
        return "—"
    return f"{number:+.{digits}f}%" if signed else f"{number:.{digits}f}%"


def _when(value: Any) -> str:
    stamp = pd.to_datetime(value, utc=True, errors="coerce")
    if pd.isna(stamp):
        return "—"
    return stamp.tz_convert(mlm._LOCAL_TZ).strftime("%d %b %Y, %H:%M")


def _month(value: Any) -> str:
    stamp = pd.to_datetime(value, errors="coerce")
    return stamp.strftime("%b %Y") if pd.notna(stamp) else "—"


LIVE_LABEL = "Live forecast (scored)"
BACKTEST_LABEL = "Back-test (held-out past month)"


def _section(kicker: str, title: str, sub: str = "") -> None:
    st.html(
        f'<div class="ml-section"><div class="ml-section-kicker">{escape(kicker)}</div>'
        f'<div class="ml-section-title">{escape(title)}</div>'
        + (f'<p class="ml-section-sub">{escape(sub)}</p>' if sub else "")
        + "</div>"
    )


def _kpis(items: list[tuple[str, str, str, str, str]]) -> None:
    cards = "".join(
        f'<div class="ml-kpi" style="--a:{a};--b:{b};">'
        f'<div class="ml-kpi-label">{escape(label)}</div>'
        f'<div class="ml-kpi-value">{escape(value)}</div>'
        f'<div class="ml-kpi-note">{escape(note)}</div></div>'
        for label, value, note, a, b in items
    )
    st.html(f'<div class="ml-kpi-grid">{cards}</div>')


def _empty(title: str, body: str, command: str | None = None) -> None:
    command_html = f'<br>Generate it with <code>{escape(command)}</code>' if command else ""
    st.html(f'<div class="ml-empty"><b>{escape(title)}</b><br>{escape(body)}{command_html}</div>')


def _notice(text: str, bad: bool = False) -> None:
    st.html(f'<div class="ml-notice{" ml-bad" if bad else ""}">{text}</div>')


def _chart(chart) -> None:
    st.altair_chart(chart.configure_view(stroke=None), width="stretch")


def _axis(**kwargs) -> alt.Axis:
    return alt.Axis(labelColor="#657891", titleColor=NAVY, gridColor="#E8EDF5", **kwargs)


# ------------------------------------------------------------
# Data loading (cached; refreshed on demand)
# ------------------------------------------------------------

@st.cache_data(ttl=120, show_spinner=False)
def _load(root: str, scope: str | None = None) -> dict[str, Any]:
    return mlm.load_snapshot(Path(root), scope)


def _start_ml_job(label: str, script: str, arguments: tuple[str, ...] = ()) -> None:
    global _ACTIVE_ML_JOB
    previous_log = _ACTIVE_ML_JOB.get("log_path") if _ACTIVE_ML_JOB else None
    if previous_log:
        Path(previous_log).unlink(missing_ok=True)

    log_file = tempfile.NamedTemporaryFile(prefix="citysignal-ml-", suffix=".log", delete=False)
    log_path = Path(log_file.name)
    process_options: dict[str, Any] = {}
    if os.name == "nt":
        process_options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        process_options["start_new_session"] = True

    try:
        process = subprocess.Popen(
            [sys.executable, "-u", str(PROJECT_ROOT / script), *arguments],
            cwd=PROJECT_ROOT,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            **process_options,
        )
        _ACTIVE_ML_JOB = {
            "label": label,
            "process": process,
            "log_path": log_path,
            "notified": False,
            "interrupted": False,
        }
    except OSError as error:
        log_path.unlink(missing_ok=True)
        st.error(str(error))
    finally:
        log_file.close()


def _interrupt_ml_job(job: dict[str, Any]) -> None:
    process: subprocess.Popen[Any] = job["process"]
    if process.poll() is not None:
        return

    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=15,
            )
        else:
            os.killpg(process.pid, signal.SIGTERM)
    except (OSError, subprocess.SubprocessError):
        try:
            process.terminate()
        except OSError:
            pass

    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        if os.name != "nt":
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except OSError:
                pass
        else:
            process.kill()
        process.wait()
    job["interrupted"] = True


def _read_job_log(path: Path) -> str:
    try:
        with path.open("rb") as log_file:
            log_file.seek(0, os.SEEK_END)
            log_file.seek(max(0, log_file.tell() - 16000))
            return log_file.read().decode("utf-8", errors="replace").strip() or "Starting…"
    except OSError:
        return "Job output is not available."


@st.fragment(run_every="1s")
def _render_ml_job_status() -> None:
    job = _ACTIVE_ML_JOB
    if not job:
        return

    process: subprocess.Popen[Any] = job["process"]
    return_code = process.poll()
    if return_code is not None:
        if not job["notified"]:
            job["notified"] = True
            if return_code == 0:
                st.session_state["ml_job_refresh"] = True
            st.rerun()
        return

    with st.status(f"Running {job['label']}…", state="running", expanded=True):
        st.code(_read_job_log(job["log_path"]), language=None)
        if st.button("Interrupt run", key="ml_job_interrupt"):
            _interrupt_ml_job(job)
            st.rerun()


def _render_ml_job_result(job: dict[str, Any]) -> None:
    process: subprocess.Popen[Any] = job["process"]
    return_code = process.poll()
    if job["interrupted"]:
        title, state = f"{job['label']} interrupted", "error"
    elif return_code:
        title, state = f"{job['label']} failed (exit {return_code})", "error"
    else:
        title, state = f"{job['label']} complete", "complete"
    with st.status(title, state=state, expanded=False):
        st.code(_read_job_log(job["log_path"]), language=None)


def _job_controls() -> bool:
    refresh = st.session_state.pop("ml_job_refresh", False)
    _section("Run ML Jobs", "Run a forecasting or detection workflow")
    running = bool(_ACTIVE_ML_JOB and _ACTIVE_ML_JOB["process"].poll() is None)
    columns = st.columns(3)
    jobs = (
        ("Run forecasting pipeline", "run_citysignal_forecasting_pipepline.py", ()),
        ("Run trend & anomaly detection", "run_citysignal_trend_anomaly_detection.py", ()),
        ("Run best-model forecast", "run_citysignal_best_model_forecast.py", ()),
    )
    for column, (label, script, arguments) in zip(columns, jobs):
        with column:
            if st.button(label, key=f"ml_job_{script}", width="stretch", disabled=running):
                _start_ml_job(label, script, arguments)
    running = bool(_ACTIVE_ML_JOB and _ACTIVE_ML_JOB["process"].poll() is None)
    if running:
        _render_ml_job_status()
    elif _ACTIVE_ML_JOB:
        _render_ml_job_result(_ACTIVE_ML_JOB)
    return refresh


# ------------------------------------------------------------
# Tab 1 - Model selection & experiments
# ------------------------------------------------------------

def _tab_selection(snap: dict[str, Any]) -> None:
    run = snap.get("selection")
    _section(
        "Model Selection & Experiments",
        "Which forecasting model was chosen, and why",
        "Every candidate was scored on the same rolling validation windows. "
        "The model with the lowest average error (MAE) is selected, then checked "
        "on a final holdout period it never saw.",
    )
    if not run:
        _empty(
            "No model-selection run has been saved yet.",
            "Run the forecasting agent once to compare models and save a winner.",
            "python .\\run_citysignal_forecasting_pipepline.py",
        )
        return

    results = run["results"]
    table: pd.DataFrame = snap.get("candidates", pd.DataFrame())
    evaluated = table[table["status"] != "Failed"] if not table.empty else table
    selected = table[table["status"] == "Selected"] if not table.empty else table
    test = results.get("test_metrics") or {}

    for failure in snap.get("later_failures") or []:
        _notice(
            f"<strong>Newer attempt failed:</strong> run <code>{escape(failure['run_id'])}</code> "
            f"({escape(_when(failure['started_at']))}) ended with status "
            f"<strong>{escape(failure['status'])}</strong>: {escape(str(failure.get('error') or 'no detail'))}. "
            "Results below come from the latest successful selection run.",
            bad=True,
        )

    sel_mae = selected["validation_mae"].iloc[0] if not selected.empty else None
    _kpis([
        ("Candidates Evaluated", f"{len(evaluated)} of {len(table)}",
         f"{(table['status'] == 'Failed').sum()} could not be evaluated", BLUE, "#F0F5FF"),
        ("Selected Model", mlm.version_model_name(results.get("selected_model"), results.get("model_version"),
                                                  snap.get("registry")),
         selected["candidate"].iloc[0] if not selected.empty else "—", GREEN, "#EDF9F4"),
        ("Validation Error (MAE)", _num(sel_mae),
         f"avg miss per month over {results.get('validation_windows', '—')} windows", GOLD, "#FFFAEC"),
        ("Holdout Accuracy", _pct(test.get("smape")),
         f"avg % miss (sMAPE) on {_month((results.get('test_period') or {}).get('start'))}–"
         f"{_month((results.get('test_period') or {}).get('end'))}", NAVY, "#EEF2F8"),
    ])

    counts = table["status"].value_counts() if not table.empty else {}
    st.html('<div class="ml-pills">' + "".join(
        f'<span class="ml-pill" style="--c:{STATUS_COLORS[s]}"><i></i>{s}: {int(counts.get(s, 0))}</span>'
        for s in ("Selected", "Rejected", "Candidate", "Failed")
    ) + "</div>")

    # Rationale: deterministic comparison + the text the pipeline stored.
    builtins = evaluated[evaluated["type"] == "Built-in"]
    best_builtin = builtins.sort_values("validation_mae").iloc[0] if not builtins.empty else None
    facts = []
    if sel_mae is not None and best_builtin is not None and best_builtin["validation_mae"]:
        gain = (1 - sel_mae / best_builtin["validation_mae"]) * 100
        facts.append(
            f"Lowest validation MAE of {len(evaluated)} evaluated candidates "
            f"({_num(sel_mae)} vs {_num(best_builtin['validation_mae'])} for the strongest built-in "
            f"benchmark, {escape(best_builtin['candidate'])}: {gain:.0f}% lower)."
        )
    if test:
        facts.append(
            f"Final holdout check: MAE {_num(test.get('mae'))}, RMSE {_num(test.get('rmse'))}, "
            f"sMAPE {_pct(test.get('smape'))}."
        )
    if results.get("promotion_status"):
        facts.append(f"Registry outcome: {escape(str(results['promotion_status']))}.")
    same_run = (snap.get("forecast") or {}).get("run_id") == run.get("run_id")
    behaviour = mlm.constant_growth_behaviour(
        results, snap.get("history"), snap.get("future") if same_run else None)
    if behaviour:
        parts = [f"{name} months = same month last year × {ratio:.3f} ({ratio - 1:+.1%})"
                 for name, ratio in behaviour.items()]
        facts.append(
            "<strong>In practice this model is a fixed growth rate:</strong> "
            + "; ".join(parts).capitalize()
            + ". Each fit applies one average year-over-year growth rate to every month, so it does not "
            "react when recent growth speeds up or slows down."
        )
    rationale = results.get("rationale") or results.get("deployment_decision")
    st.html(
        ML_CSS + '<div class="ml-card"><div class="ml-card-title">Selection rationale</div>'
        + "<br>".join(facts)
        + (f'<br><br><span style="color:#657891">Rationale recorded with the run:</span> '
           f'<em>{escape(str(rationale))}</em>' if rationale else "")
        + "</div>"
    )

    if not evaluated.empty:
        chart_data = evaluated[evaluated["validation_mae"] > 0]
        # Log bars need a positive baseline; a zero baseline makes Vega-Lite draw nothing.
        base = 10 ** np.floor(np.log10(chart_data["validation_mae"].min())) if not chart_data.empty else 1
        top = 10 ** np.ceil(np.log10(chart_data["validation_mae"].max())) if not chart_data.empty else 10
        chart_data = chart_data.assign(baseline=base)
        bars = alt.Chart(chart_data).mark_bar(cornerRadiusEnd=4).encode(
            y=alt.Y("candidate:N", sort=alt.EncodingSortField("validation_mae", order="ascending"),
                    title=None, axis=_axis(labelLimit=260)),
            x=alt.X("validation_mae:Q", scale=alt.Scale(type="log", domain=[base, top]),
                    title="Validation MAE (log scale; lower is better)", axis=_axis(format="~s")),
            x2="baseline:Q",
            color=alt.Color("status:N", scale=alt.Scale(
                domain=list(STATUS_COLORS), range=list(STATUS_COLORS.values())), legend=alt.Legend(title=None, orient="top")),
            tooltip=[
                alt.Tooltip("candidate:N", title="Candidate"),
                alt.Tooltip("type:N", title="Type"),
                alt.Tooltip("status:N", title="Status"),
                alt.Tooltip("validation_mae:Q", title="Validation MAE", format=",.0f"),
                alt.Tooltip("validation_mae_std:Q", title="MAE std across windows", format=",.0f"),
                alt.Tooltip("validation_smape:Q", title="Validation sMAPE %", format=".1f"),
            ],
        ).properties(height=alt.Step(26))  # one fixed row per candidate; a total height gets squeezed
        _chart(bars)

    view = table.assign(
        note=table.apply(
            lambda r: r["error"] if isinstance(r["error"], str) and r["error"]
            else (f"reused from run {r['source']}" if r["type"].startswith("LLM-generated") and r["source"] != "this run" else ""),
            axis=1,
        )
    )
    st.dataframe(
        view[["candidate", "type", "status", "validation_mae", "validation_mae_std",
              "validation_rmse", "validation_smape", "windows", "note"]],
        hide_index=True,
        width="stretch",
        column_config={
            "candidate": "Candidate",
            "type": "Type",
            "status": "Status",
            "validation_mae": st.column_config.NumberColumn("MAE", format="%,.0f"),
            "validation_mae_std": st.column_config.NumberColumn("MAE ± (std)", format="%,.0f"),
            "validation_rmse": st.column_config.NumberColumn("RMSE", format="%,.0f"),
            "validation_smape": st.column_config.NumberColumn("sMAPE %", format="%.1f"),
            "windows": "Windows",
            "note": st.column_config.TextColumn("Note", width="large"),
        },
    )
    st.caption(
        "MAE: average absolute miss in requests per month. sMAPE: average percentage miss. "
        "Rejected = evaluated but not the lowest error. Failed = could not be evaluated (reason in Note)."
    )

    decisions = results.get("agent_decisions") or {}
    with st.expander("Experiment history & model version"):
        steps = []
        cand_by_id = table.set_index("candidate_id") if not table.empty else pd.DataFrame()
        for number, call in enumerate(decisions.get("tool_trace") or [], start=1):
            outcome = call.get("result") or {}
            arguments = call.get("arguments") or {}
            name = call.get("name")
            if outcome.get("error"):
                result_text = "Failed: " + str(outcome["error"])
            elif outcome.get("experiment_id") and outcome["experiment_id"] in cand_by_id.index:
                row = cand_by_id.loc[outcome["experiment_id"]]
                result_text = f"{row['candidate']}: MAE {_num(row['validation_mae'])}"
            elif name == "finish":
                result_text = f"Finished with {arguments.get('experiment_id', '—')} ({arguments.get('deployment_action', '—')})"
            else:
                result_text = "Completed"
            steps.append({"Step": number, "Tool": str(name).replace("_", " "), "Result": result_text})
        if steps:
            st.dataframe(pd.DataFrame(steps), hide_index=True, width="stretch")
        else:
            st.caption("This run has no recorded experiment steps (automatic selection).")
        config = results.get("configuration") or {}
        info = {
            "Run": run["run_id"],
            "Completed": _when(run["time"]),
            "Scope": mlm.scope_label(config),
            "Model version": results.get("model_version") or "—",
            "Deployment action": results.get("deployment_action") or "—",
            "Selection agent (local LLM)": decisions.get("model") or "—",
            "Tool calls used": decisions.get("tool_calls", "—"),
            "Validation origins": ", ".join(_month(o) for o in results.get("validation_origins") or []) or "—",
            "Candidate models configured": ", ".join(config.get("candidate_models") or []) or "—",
        }
        st.dataframe(
            pd.DataFrame({"Item": list(info), "Value": [str(v) for v in info.values()]}),
            hide_index=True, width="stretch",
        )


# ------------------------------------------------------------
# Tab 2 - Forecasting
# ------------------------------------------------------------

def _tab_forecasting(snap: dict[str, Any]) -> None:
    run = snap.get("forecast")
    _section(
        "Forecasting",
        "What the selected model expects next",
        "Historical monthly values, the latest forecast with its uncertainty range, "
        "and how close the model came on the most recent months it was tested on.",
    )
    if not run:
        _empty("No forecast has been saved yet.", "Run a forecast to populate this view.",
               "python .\\run_citysignal_best_model_forecast.py")
        return

    results = run["results"]
    history: pd.DataFrame | None = snap.get("history")
    future: pd.DataFrame | None = snap.get("future")
    holdout: pd.DataFrame | None = snap.get("holdout")
    selection = snap.get("selection")
    if future is None or future.empty:
        _empty("The latest forecast run has no forecast values.", f"Run {run['run_id']} saved no forecasts.csv.")
        return

    has_range = future["lower_95"].notna().any() if "lower_95" in future else False
    first = future.iloc[0]
    width = (first["upper_95"] - first["lower_95"]) / 2 if has_range else None
    test = (selection["results"].get("test_metrics") or {}) if selection else {}
    _kpis([
        (f"Next Month · {_month(first['timestamp'])}", _num(first["prediction"]),
         f"range {_num(first.get('lower_95'))} – {_num(first.get('upper_95'))}" if has_range else "no range available",
         BLUE, "#F0F5FF"),
        (f"{len(future)}-Month Total", _num(future["prediction"].sum()),
         f"{_month(future['timestamp'].iloc[0])} – {_month(future['timestamp'].iloc[-1])}", NAVY, "#EEF2F8"),
        ("Uncertainty (±)", _num(width),
         "half-width of the 95% range, first month" if has_range else "model gave no interval", GOLD, "#FFFAEC"),
        ("Holdout MAE", _num(test.get("mae")),
         f"{_pct(test.get('smape'))} avg % miss on unseen months" if test else "no holdout recorded", GREEN, "#EDF9F4"),
    ])

    kind_text = (
        "This forecast reused the saved winning model on the latest data (no new model selection)."
        if run["kind"] == "forecast_only" else "This forecast was produced by the model-selection run."
    )
    st.caption(
        f"{mlm.scope_label(results.get('configuration'))} · model: {mlm.version_model_name(results.get('deployed_model'), results.get('model_version'), snap.get('registry'))} · "
        f"version {results.get('model_version', '—')} · origin {_month(results.get('forecast_origin'))} · "
        f"run {run['run_id']} ({_when(run['time'])}). {kind_text}"
    )

    columns = ["timestamp", "value", "series", "connector"]
    layers = []
    if history is not None and not history.empty:
        hist = history.rename(columns={"actual": "value"}).assign(series="Actual", connector=False)
        layers.append(hist[columns])
    fut = future.rename(columns={"prediction": "value"}).assign(series="Forecast", connector=False)
    if history is not None and not history.empty:
        # Join the forecast line to the last actual so the chart is continuous. This
        # connector is the last actual month, so it gets no Forecast point or tooltip.
        anchor = history.iloc[[-1]].rename(columns={"actual": "value"}).assign(series="Forecast", connector=True)
        fut = pd.concat([anchor[columns], fut[columns]])
    layers.append(fut[columns])
    if holdout is not None:
        layers.append(holdout.rename(columns={"prediction": "value"}).assign(
            series="Holdout prediction", connector=False)[columns])
    lines_data = pd.concat(layers, ignore_index=True)
    domain = ["Actual", "Forecast", "Holdout prediction"]
    colors = [NAVY, BLUE, GOLD]
    base = alt.Chart(lines_data).encode(
        x=alt.X("timestamp:T", title=None, axis=_axis(format="%b %Y", labelAngle=-30, grid=False)),
        y=alt.Y("value:Q", title="Monthly value", axis=_axis(format="~s")),
        color=alt.Color("series:N", scale=alt.Scale(domain=domain, range=colors), legend=alt.Legend(title=None, orient="top")),
        tooltip=[alt.Tooltip("timestamp:T", title="Month", format="%B %Y"), alt.Tooltip("series:N", title="Series"),
                 alt.Tooltip("value:Q", title="Value", format=",.0f")],
    )
    line = base.transform_filter(alt.datum.series != "Holdout prediction").mark_line(strokeWidth=3, interpolate="monotone").encode(
        strokeDash=alt.condition(alt.datum.series == "Forecast", alt.value([6, 4]), alt.value([1, 0])))
    points = base.transform_filter("!datum.connector").mark_circle(size=55)
    chart = line + points
    if has_range:
        band = alt.Chart(future).mark_area(opacity=0.15, color=BLUE).encode(
            x="timestamp:T", y="lower_95:Q", y2="upper_95:Q",
            tooltip=[alt.Tooltip("timestamp:T", title="Month", format="%B %Y"),
                     alt.Tooltip("lower_95:Q", title="Lower 95%", format=",.0f"),
                     alt.Tooltip("upper_95:Q", title="Upper 95%", format=",.0f")])
        chart = band + chart
    _chart(chart.properties(height=380))

    method = str(future["interval_method"].iloc[0]) if "interval_method" in future and future["interval_method"].notna().any() else None
    if method == "validation_errors":
        st.caption("Shaded band: approximate 95% range built from this model's own errors on the validation windows; "
                   "with few windows it is a rough guide, not a guarantee.")
    elif method == "model":
        st.caption("Shaded band: 95% prediction interval produced by the model itself.")
    elif not has_range:
        st.caption("This model did not provide an uncertainty range for this forecast.")

    left, right = st.columns([1, 1])
    with left:
        st.markdown("**Forecast by month**")
        st.dataframe(
            future.assign(month=future["timestamp"].dt.strftime("%b %Y"))[["month", "prediction", "lower_95", "upper_95"]],
            hide_index=True, width="stretch",
            column_config={
                "month": "Month",
                "prediction": st.column_config.NumberColumn("Forecast", format="%,.0f"),
                "lower_95": st.column_config.NumberColumn("Lower 95%", format="%,.0f"),
                "upper_95": st.column_config.NumberColumn("Upper 95%", format="%,.0f"),
            },
        )
    with right:
        st.markdown("**Actual vs predicted (final holdout)**")
        if holdout is None:
            st.caption("The selection run recorded no holdout comparison.")
        else:
            st.dataframe(
                holdout.assign(month=holdout["timestamp"].dt.strftime("%b %Y"))[
                    ["month", "actual", "prediction", "error", "abs_pct_error"]],
                hide_index=True, width="stretch",
                column_config={
                    "month": "Month",
                    "actual": st.column_config.NumberColumn("Actual", format="%,.0f"),
                    "prediction": st.column_config.NumberColumn("Predicted", format="%,.0f"),
                    "error": st.column_config.NumberColumn("Error", format="%+,.0f"),
                    "abs_pct_error": st.column_config.NumberColumn("% miss", format="%.1f%%"),
                },
            )
            st.caption("Holdout months were hidden from model selection and used only to test the chosen model.")


# ------------------------------------------------------------
# Tab 3 - Trend prediction
# ------------------------------------------------------------

def _tab_trends(snap: dict[str, Any]) -> None:
    _section(
        "Trend Prediction",
        "Where demand is heading, by agency and borough",
        "Projected direction comes from the latest multi-level forecast; observed direction "
        "comes from the actual history behind the latest forecast.",
    )

    change = snap.get("recent_change")
    forecast = snap.get("forecast")
    if change:
        scope = mlm.scope_label((forecast["results"].get("configuration")) if forecast else None)
        _kpis([
            ("Observed: Last 3 vs Prior 3 Months", _pct(change["change_pct"], signed=True),
             f"{scope}: avg {_num(change['last3_avg'])} vs {_num(change['prev3_avg'])}", NAVY, "#EEF2F8"),
            ("Observed: vs Same Months Last Year", _pct(change["yoy_pct"], signed=True),
             "last 3 months vs the same 3 months a year earlier", BLUE, "#F0F5FF"),
            ("Projected Groups Rising", str(int((snap["projected_trends"]["direction"] == "Rising").sum()))
             if snap.get("projected_trends") is not None else "—",
             f"change ≥ +{mlm.TREND_DIRECTION_PCT:.0f}% across the forecast horizon", RED, "#FFF0F3"),
            ("Projected Groups Falling", str(int((snap["projected_trends"]["direction"] == "Falling").sum()))
             if snap.get("projected_trends") is not None else "—",
             f"change ≤ −{mlm.TREND_DIRECTION_PCT:.0f}% across the forecast horizon", BLUE, "#F0F5FF"),
        ])

    trends: pd.DataFrame | None = snap.get("projected_trends")
    run = snap.get("multilevel")
    if trends is None or trends.empty:
        _empty("No multi-level forecast has been saved yet.",
               "Projected trends across agencies and boroughs need a multi-level forecast run.",
               "python .\\run_citysignal_multilevel_forecast.py")
    else:
        selection = snap.get("group_selection")
        if selection is not None and "group" in selection:
            trends = trends.merge(
                selection[["group", "validation_smape", "test_smape"]], on="group", how="left")
        levels = [lvl for lvl in LEVEL_LABELS if lvl in set(trends["level"])]
        level = st.radio(
            "Level", levels, format_func=lambda v: LEVEL_LABELS[v], horizontal=True,
            index=levels.index("agency") if "agency" in levels else 0, key="ml_trend_level",
        )
        view = trends[trends["level"] == level].sort_values("change_pct")
        horizon_text = f"{_month(view['first_month'].min())} → {_month(view['last_month'].max())}"
        bars = alt.Chart(view).mark_bar(cornerRadiusEnd=4).encode(
            y=alt.Y("name:N", sort=alt.EncodingSortField("change_pct", order="descending"), title=None,
                    axis=_axis(labelLimit=240)),
            x=alt.X("change_pct:Q", title=f"Projected change, {horizon_text} (%)", axis=_axis()),
            color=alt.Color("direction:N", scale=alt.Scale(domain=list(DIRECTION_COLORS),
                            range=list(DIRECTION_COLORS.values())), legend=alt.Legend(title=None, orient="top")),
            tooltip=[alt.Tooltip("name:N", title="Group"), alt.Tooltip("direction:N", title="Direction"),
                     alt.Tooltip("change_pct:Q", title="Change %", format="+.1f"),
                     alt.Tooltip("first_value:Q", title=_month(view["first_month"].min()), format=",.0f"),
                     alt.Tooltip("last_value:Q", title=_month(view["last_month"].max()), format=",.0f"),
                     alt.Tooltip("model:N", title="Model")],
        ).properties(height=alt.Step(28))  # one fixed row per group; a total height gets squeezed
        _chart(bars)
        st.dataframe(
            view.assign(model=view["model"].map(mlm.model_label))[
                ["name", "direction", "change_pct", "first_value", "last_value", "horizon_total",
                 "model"] + [c for c in ("validation_smape", "test_smape") if c in view]],
            hide_index=True, width="stretch",
            column_config={
                "name": "Group",
                "direction": "Direction",
                "change_pct": st.column_config.NumberColumn("Change %", format="%+.1f"),
                "first_value": st.column_config.NumberColumn(_month(view["first_month"].min()), format="%,.0f"),
                "last_value": st.column_config.NumberColumn(_month(view["last_month"].max()), format="%,.0f"),
                "horizon_total": st.column_config.NumberColumn("Horizon total", format="%,.0f"),
                "model": "Model",
                "validation_smape": st.column_config.NumberColumn("Validation sMAPE %", format="%.1f"),
                "test_smape": st.column_config.NumberColumn("Holdout sMAPE %", format="%.1f"),
            },
        )
        skipped = selection[selection["status"] != "forecast"] if selection is not None and "status" in selection else None
        st.caption(
            f"Source: multi-level run {run['run_id']} ({_when(run['time'])}). Values are reconciled so "
            f"every level adds up to the citywide forecast. Direction uses a ±{mlm.TREND_DIRECTION_PCT:.0f}% display "
            "threshold. Projected changes include normal seasonality (for example winter heat complaints), "
            "so a rising projection is not by itself a deterioration."
            + (f" Not forecast (too little history): {', '.join(mlm.group_name(g) for g in skipped['group'])}."
               if skipped is not None and not skipped.empty else "")
        )

    _section("Trend Detection", "Sustained changes flagged by the trend detector")
    detection = snap.get("trend_anomaly")
    entries = ((detection or {}).get("findings") or {}).get("findings", {}).get("trend") if detection else None
    if detection is None:
        _empty(
            "The trend detector has not produced any output yet.",
            "It compares every service, borough and satisfaction metric with its seasonal baseline "
            "and flags sustained increases, decreases or worsening delays.",
            "python .\\run_citysignal_trend_anomaly_detection.py --no-agent",
        )
    elif "trend" not in detection["scans"] and entries is None:
        _empty("The latest detection run did not include trend analysis.", f"Run {detection['run_id']} covered anomalies only.")
    else:
        _render_detection(detection, "trend", entries or [])


# ------------------------------------------------------------
# Tab 4 - Anomaly detection
# ------------------------------------------------------------

def _latest_z(row: pd.Series) -> float | None:
    if pd.notna(row.get("latest_z")):
        return float(row["latest_z"])
    scores = [v for v in mlm.parse_list(row.get("recent_z_scores")) if v is not None]
    return float(scores[-1]) if scores else None


def _render_detection(detection: dict[str, Any], analysis: str, entries: list[dict[str, Any]]) -> None:
    scan: pd.DataFrame | None = detection["scans"].get(analysis)
    flagged_keys = {(e["metric"], e["group_id"]) for e in entries}
    if scan is not None and not scan.empty:
        counts = scan["classification"].value_counts()
        pills = "".join(
            f'<span class="ml-pill" style="--c:{RED if (scan[scan.classification == c][["metric","group_id"]].apply(tuple, axis=1).isin(flagged_keys)).any() else MUTED}">'
            f'<i></i>{escape(str(c).replace("_", " "))}: {int(n)}</span>'
            for c, n in counts.items()
        )
        st.html(f'<div class="ml-pills">{pills}</div>')
    if not entries:
        st.html(f'<div class="ml-card">No group was flagged in run <b>{escape(detection["run_id"])}</b>. '
                         f'{len(scan) if scan is not None else 0} groups were scanned.</div>')
        return
    rows = []
    lookup = scan.set_index(["metric", "group_id"]) if scan is not None and not scan.empty else None
    for entry in entries:
        scan_row = lookup.loc[(entry["metric"], entry["group_id"])] if lookup is not None and (entry["metric"], entry["group_id"]) in lookup.index else None
        if isinstance(scan_row, pd.DataFrame):
            scan_row = scan_row.iloc[0]
        rows.append({
            "Metric": scan_row["metric_label"] if scan_row is not None and "metric_label" in scan_row else entry["metric"],
            "Group": entry["group_id"],
            "Finding": str(entry["classification"]).replace("_", " "),
            "Month": str(scan_row.get("latest_month"))[:7] if scan_row is not None else "—",
            "Score (z)": _latest_z(scan_row) if scan_row is not None else None,
            "Metric priority": scan_row.get("priority") if scan_row is not None else None,
            "Expected vs observed": entry.get("measured"),
            "Caution": entry.get("sample_caution") or "",
        })
    st.dataframe(
        pd.DataFrame(rows), hide_index=True, width="stretch",
        column_config={"Score (z)": st.column_config.NumberColumn(format="%+.2f"),
                       "Expected vs observed": st.column_config.TextColumn(width="large")},
    )
    st.caption(
        f"Source: detection run {detection['run_id']} ({_when(detection['time'])}). "
        "Score = how many standard deviations the latest month sits from its baseline. "
        "Priority is the metric priority defined by the detection rules."
    )
    charts = [p for p in detection["charts"] if p.name.startswith(f"{analysis}_")]
    if charts:
        with st.expander(f"Charts ({len(charts)})"):
            columns = st.columns(2)
            for index, path in enumerate(charts):
                columns[index % 2].image(str(path), width="stretch")


def _tab_anomalies(snap: dict[str, Any]) -> None:
    _section(
        "Anomaly Detection",
        "Unusual months compared with their normal baseline",
        "An anomaly is a single month far outside what its history predicts, after normal months.",
    )
    detection = snap.get("trend_anomaly")
    entries = ((detection or {}).get("findings") or {}).get("findings", {}).get("anomaly") if detection else None
    if detection is None:
        _empty(
            "The anomaly detector has not produced any output yet.",
            "It checks the latest month of every service, borough and satisfaction metric against a seasonal "
            "baseline and flags one-month spikes, drops, unusually long resolution times and satisfaction drops.",
            "python .\\run_citysignal_trend_anomaly_detection.py --no-agent",
        )
    elif "anomaly" not in detection["scans"] and entries is None:
        _empty("The latest detection run did not include anomaly analysis.", f"Run {detection['run_id']} covered trends only.")
    else:
        _render_detection(detection, "anomaly", entries or [])


# ------------------------------------------------------------
# Tab 5 - Model health
# ------------------------------------------------------------

def _check(status: str, title: str, text: str) -> str:
    color, background = {
        "ok": (GREEN, "#DFF5ED"),
        "watch": (GOLD, "#FFF4D9"),
        "alert": (RED, "#FFE3E9"),
        "off": (MUTED, "#EEF2F8"),
    }[status]
    label = {"ok": "OK", "watch": "Watch", "alert": "Alert", "off": "Not active"}[status]
    return (f'<div class="ml-check" style="--c:{color};--b:{background}">'
            f'<span class="ml-check-badge">{label}</span><div>'
            f'<div class="ml-check-title">{escape(title)}</div>'
            f'<div class="ml-check-text">{escape(text)}</div></div></div>')


def health_checks(snap: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(status, title, explanation) for each monitoring signal, from saved outputs only."""
    checks: list[tuple[str, str, str]] = []
    registry = snap.get("registry")
    forecast = snap.get("forecast")
    results = (forecast or {}).get("results", {})

    active = (registry or {}).get("active")
    if active:
        checks.append(("ok", "Active model version",
                       f"{mlm.active_model_name(registry)}"
                       + (f" (written by {active['generator']})" if active.get("generator") and active.get("source") else "")
                       + f" · version {active['version_id']} "
                       f"(since {_when(active['created_at'])})."))
    else:
        checks.append(("alert", "Active model version", "No model version is marked active in the registry."))

    scored = registry["forecasts"] if registry else pd.DataFrame()
    if scored.empty:
        checks.append(("off", "Live forecast scoring", "No forecasts are recorded in the registry yet."))
    else:
        done = scored[scored["evaluated"] == 1]
        pending = scored[scored["evaluated"] == 0]
        if done.empty:
            months = [_month(t) for t in sorted(pd.to_datetime(pending["target_timestamp"]).unique())]
            checks.append(("watch", "Live forecast scoring",
                           f"{len(pending)} forecasts from {pending['run_id'].nunique()} run(s) await actuals "
                           f"for {', '.join(months)}. Scoring starts once those months close and the "
                           "forecasting pipeline is rerun."))
        else:
            checks.append(("ok", "Live forecast scoring",
                           f"{len(done)} forecasts scored against actuals; average miss {_num(done['absolute_error'].mean())}."))

    monitoring = results.get("forecast_monitoring") or {}
    alerts = [
        item for items in (monitoring.get("rolling_performance_by_horizon") or {}).values()
        for item in items if item.get("deterioration_alert")
    ]
    limit = _alert_limit(monitoring, _holdout_mae(snap))
    if alerts:
        checks.append(("alert", "Performance deterioration",
                       f"{len(alerts)} horizon(s) exceeded the error limit for "
                       f"{monitoring.get('deterioration_consecutive_windows')} consecutive windows."))
    elif limit is None:
        checks.append(("off", "Performance deterioration",
                       "No error limit (max_rolling_mae) is configured, so deterioration alerts cannot fire."))
    elif not any((monitoring.get("rolling_performance_by_horizon") or {}).values()):
        checks.append(("watch", "Performance deterioration",
                       f"Alert limit {_num(limit)} is set; waiting for the first forecasts to be scored."))
    else:
        checks.append(("ok", "Performance deterioration",
                       f"Rolling error within the configured limit of {_num(limit)}."))

    if "retraining_signal" in results:
        checks.append(("alert" if results["retraining_signal"] else "ok", "Retraining signal",
                       str(results.get("retraining_signal_reason") or "")))

    try:
        schedule = ml_scheduler.status(registry) if registry else {"state": "stopped"}
    except Exception:  # A broken scheduler state must not hide the other checks.
        schedule = {"state": "stopped"}
    state = schedule["state"]
    if state in ("running", "external"):
        checks.append(("ok", "Scheduled monitoring",
                       f"Running; reruns the forecasting workflow {_interval_text(schedule['interval_minutes'])}."))
    elif state == "starting":
        checks.append(("watch", "Scheduled monitoring", "Starting; waiting for the scheduler's first heartbeat."))
    elif state in ("stalled", "failed"):
        checks.append(("alert", "Scheduled monitoring",
                       "The scheduler stopped sending heartbeats. See the Scheduled Monitoring panel below."))
    else:
        checks.append(("off", "Scheduled monitoring",
                       "Scheduled monitoring is off. Turn it on in the Scheduled Monitoring panel below."))
    return checks


def _holdout_mae(snap: dict[str, Any]) -> float | None:
    """Holdout-test MAE of the shown scope's latest model-selection run."""
    mae = (((snap.get("selection") or {}).get("results") or {}).get("test_metrics") or {}).get("mae")
    return float(mae) if mae else None


def _alert_limit(monitoring: dict[str, Any], holdout: float | None = None) -> float | None:
    """The limit the next run applies for this scope, else the one the last run used.

    A fixed max_rolling_mae applies to every scope; otherwise the limit is
    max_rolling_mae_multiple x this scope's own holdout MAE (ml.forecast_store.alert_limit).
    """
    config = ml_scheduler.forecast_config()
    if config.get("max_rolling_mae") is not None:
        return float(config["max_rolling_mae"])
    multiple = config.get("max_rolling_mae_multiple")
    if multiple and holdout:
        return float(multiple) * holdout
    return monitoring.get("max_rolling_mae")


def _interval_text(minutes: int) -> str:
    if minutes % 1440 == 0:
        return "every day" if minutes == 1440 else f"every {minutes // 1440} days"
    if minutes % 60 == 0:
        return "every hour" if minutes == 60 else f"every {minutes // 60} hours"
    return f"every {minutes} minutes"


def _deterioration(snap: dict[str, Any], registry: dict[str, Any]) -> None:
    results = (snap.get("forecast") or {}).get("results", {})
    monitoring = results.get("forecast_monitoring") or {}
    configuration = results.get("configuration") or registry.get("configuration") or {}
    window = int(configuration.get("rolling_performance_window", 6))
    consecutive = int(monitoring.get("deterioration_consecutive_windows")
                      or configuration.get("deterioration_consecutive_windows", 3))
    limit = _alert_limit(monitoring, _holdout_mae(snap))
    # Reference error: the active version's final holdout (recent unseen months) when
    # available, otherwise its rolling-validation MAE.
    active = registry.get("active") or {}
    sel_results = (snap.get("selection") or {}).get("results", {})
    holdout = (sel_results.get("test_metrics") or {}).get("mae") \
        if sel_results.get("model_version") == active.get("version_id") else None
    baseline = holdout if holdout is not None else ((active.get("metrics") or {}).get("mae") or {}).get("mean")
    baseline_label = "Holdout error" if holdout is not None else "Validation error"
    scored = registry["forecasts"]
    done = scored[scored["evaluated"] == 1] if not scored.empty else scored
    pending = scored[scored["evaluated"] == 0] if not scored.empty else scored

    _section(
        "Performance Deterioration",
        "Is the model getting less accurate on real months?",
        f"Each forecast is scored once the actual value for its month is loaded. The pipeline averages the "
        f"latest {window} scored forecasts per horizon (rolling MAE) and raises a retraining signal when that "
        f"stays above the alert limit for {consecutive} consecutive checks.",
    )
    rolling = [
        dict(item, horizon=int(horizon))
        for horizon, items in (monitoring.get("rolling_performance_by_horizon") or {}).items()
        for item in items
    ]
    latest = min(rolling, key=lambda r: r["horizon"]) if rolling else None
    alerts = [r for r in rolling if r.get("deterioration_alert")]
    if alerts:
        status = ("Deteriorating", f"{len(alerts)} horizon(s) above the limit", RED, "#FFE3E9")
    elif limit is None:
        status = ("Alerts off", "no alert limit configured", MUTED, "#EEF2F8")
    elif done.empty:
        status = ("Waiting", "no scored forecasts yet", GOLD, "#FFFAEC")
    else:
        status = ("Within limit", f"rolling error below {_num(limit)}", GREEN, "#EDF9F4")
    _kpis([
        ("Deterioration Status", *status),
        ("Forecasts Scored", f"{len(done)} of {len(scored)}", f"{len(pending)} waiting for actuals", BLUE, "#F0F5FF"),
        ("Live Rolling MAE", _num(latest["mae"]) if latest else "—",
         f"{latest['horizon']}-month-ahead, last {latest['matched_forecasts']} scored" if latest
         else "needs scored forecasts", NAVY, "#EEF2F8"),
        ("Alert Limit (MAE)", _num(limit) if limit is not None else "Not set",
         f"{baseline_label.lower()} {_num(baseline)}", GOLD, "#FFFAEC"),
    ])

    if done.empty and not pending.empty:
        months = [_month(t) for t in sorted(pd.to_datetime(pending["target_timestamp"]).unique())]
        _notice(f"<strong>Nothing to score yet.</strong> {len(pending)} forecast(s) are waiting for actual data for "
                f"{escape(', '.join(months))}. They are scored automatically the next time the forecasting pipeline "
                "runs after those months are loaded; scheduled monitoring below does this on its interval.")
    if limit is None:
        _notice("<strong>Deterioration alerts are switched off.</strong> No alert limit is set "
                "(<code>max_rolling_mae</code> and <code>max_rolling_mae_multiple</code> in "
                "<code>ml/forecast_config.json</code> are empty, or this scope has no holdout result yet), so forecasts are "
                "scored but no deterioration alert or retraining signal can fire. Set it to the largest average "
                f"monthly miss managers will accept; the model's {baseline_label.lower()} ({_num(baseline)}) is a "
                "useful reference.")
    elif not rolling:
        _notice(f"<strong>Alert limit: {_num(limit)} requests per month.</strong> An alert fires when the model's "
                f"average miss over its latest {window} scored forecasts stays above this for {consecutive} checks "
                f"in a row"
                + (f" ({float(limit) / baseline:.1f}× its {baseline_label.lower()} of {_num(baseline)})" if baseline else "")
                + ". Each scope gets its own limit: <code>max_rolling_mae_multiple</code> × that scope's holdout "
                "error, unless a fixed <code>max_rolling_mae</code> is set (<code>ml/forecast_config.json</code>).")

    backtests = snap.get("backtests")
    frames = []
    if not done.empty:
        frames.append(done.assign(source=LIVE_LABEL))
    if backtests is not None and not backtests.empty:
        frames.append(backtests.assign(source=BACKTEST_LABEL))
    if frames:
        view = pd.concat(frames, ignore_index=True)
        view = view.assign(
            month=pd.to_datetime(view["target_timestamp"]),
            ahead=view["horizon"].map(lambda h: f"{int(h)} month{'' if int(h) == 1 else 's'} ahead"),
        )
        encoding = dict(
            x=alt.X("month:T", title=None, axis=_axis(format="%b %Y", labelAngle=-30, grid=False)),
            y=alt.Y("absolute_error:Q", title="Forecast miss (absolute error)", axis=_axis(format="~s")),
            color=alt.Color("ahead:N", legend=alt.Legend(title=None, orient="top")),
            tooltip=[alt.Tooltip("source:N", title="Type"), alt.Tooltip("month:T", title="Month", format="%B %Y"),
                     alt.Tooltip("ahead:N", title="Horizon"),
                     alt.Tooltip("prediction:Q", title="Forecast", format=",.0f"),
                     alt.Tooltip("actual:Q", title="Actual", format=",.0f"),
                     alt.Tooltip("absolute_error:Q", title="Miss", format=",.0f")],
        )
        live = view[view["source"] == LIVE_LABEL]
        tested = view[view["source"] == BACKTEST_LABEL]
        layers = []
        if not tested.empty:   # back-tests: dashed, hollow points
            layers.append(alt.Chart(tested).mark_line(strokeDash=[4, 4], strokeWidth=1.6, opacity=0.7,
                                                      point=alt.OverlayMarkDef(filled=False, size=70)).encode(**encoding))
        if not live.empty:     # live scores: solid, filled points
            layers.append(alt.Chart(live).mark_line(point=alt.OverlayMarkDef(filled=True, size=90),
                                                    strokeWidth=2.8).encode(**encoding))
        for label, value, color in ((baseline_label, baseline, MUTED), ("Alert limit", limit, RED)):
            if value is None:
                continue
            ref = pd.DataFrame({"value": [float(value)], "label": [label]})
            layers.append(alt.Chart(ref).mark_rule(color=color, strokeDash=[6, 4], strokeWidth=2).encode(y="value:Q"))
            layers.append(alt.Chart(ref).mark_text(align="left", dx=4, dy=-6, color=color, fontSize=12).encode(
                y="value:Q", text="label:N", x=alt.value(0)))
        _chart(alt.layer(*layers).properties(height=340))
        st.caption(
            f"Solid lines with filled points: live forecasts, scored once the real month arrived ({len(live)} so far). "
            f"Dashed lines with hollow points: back-tests ({len(tested)}), where each training run hid its last 1–3 "
            "known months, forecast them and was compared with the actual values. Back-tests show how accurate the "
            "model was on past data; only live points count towards the deterioration alert. Points above the dashed "
            "reference lines missed by more than the model did during validation or than the alert limit allows.")

    checks = registry.get("checks")
    if checks is not None and not checks.empty:
        with st.expander("Rolling performance checks (registry)"):
            table = checks.sort_values("window_end", ascending=False).assign(
                window=lambda d: d["window_end"].map(_month),
                model=lambda d: d["model_name"].map(mlm.model_label),
                result=lambda d: d["within_threshold"].map(lambda ok: "Within limit" if ok else "Above limit"),
            )
            st.dataframe(table[["window", "model", "horizon", "mae", "result"]], hide_index=True, width="stretch",
                         column_config={"window": "Window ending", "model": "Model", "horizon": "Months ahead",
                                        "mae": st.column_config.NumberColumn("Rolling MAE", format="%,.0f"),
                                        "result": "Result"})


SCHEDULE_STATES = {
    "running": ("Running", GREEN, "#EDF9F4"),
    "starting": ("Starting…", GOLD, "#FFFAEC"),
    "stalled": ("No heartbeat", RED, "#FFE3E9"),
    "failed": ("Stopped unexpectedly", RED, "#FFE3E9"),
    "external": ("Running (terminal)", GREEN, "#EDF9F4"),
    "stopped": ("Off", MUTED, "#EEF2F8"),
}


@st.fragment(run_every=20)
def _scheduler_panel(registry: dict[str, Any]) -> None:
    configuration = registry.get("configuration")
    try:
        info = ml_scheduler.status(registry)
    except Exception as error:
        _notice(f"<strong>Scheduler status could not be read:</strong> {escape(type(error).__name__)}: "
                f"{escape(str(error))}", bad=True)
        return
    interval = _interval_text(info["interval_minutes"])
    _section(
        "Scheduled Monitoring",
        "Keep the model checked automatically",
        f"When on, the forecasting pipeline's own scheduler runs in the background on this computer and, {interval}, "
        f"reruns the forecasting workflow for {mlm.scope_label(configuration)}: it scores earlier forecasts against "
        "newly loaded actuals, checks for deterioration and drift, reruns model selection with the local LLM agent "
        "(Ollama) and promotes a new model only if it beats the current one. The first run happens one interval "
        "after it is turned on.",
    )
    state = info["state"]
    label, color, background = SCHEDULE_STATES[state]
    _kpis([
        ("Monitoring", label, f"since {_when(info['started_at'])}" if info.get("started_at") and state != "failed"
         else "scheduler not running", color, background),
        ("Interval", interval.capitalize(), "monitoring_interval_minutes in forecast_config.json", BLUE, "#F0F5FF"),
        ("Next Scheduled Run", _when(info["next_run"]) if info.get("next_run") else "—",
         "full forecasting workflow", NAVY, "#EEF2F8"),
        ("Last Heartbeat", _when(info["last_heartbeat"]) if info.get("last_heartbeat") else "—",
         "refreshed every 30 seconds while running", GOLD, "#FFFAEC"),
    ])

    action = None
    if state in ("running", "starting", "stalled"):
        if state == "starting":
            st.caption("Checking the forecasting environment and Ollama; the first heartbeat appears within a "
                       "minute or two.")
        if state == "stalled":
            _notice("<strong>No heartbeat.</strong> The scheduler process is alive but has not reported in. "
                    "Check the log below; Ollama must be running for it to start.", bad=True)
        if st.button("■ Turn off scheduled monitoring", key="ml_schedule_stop"):
            action = "stop"
    elif state == "external":
        _notice("Scheduled monitoring was started from a terminal (<code>--serve</code>). "
                "Stop it in that terminal with Ctrl+C.")
    else:
        if state == "failed":
            _notice("<strong>The scheduler stopped unexpectedly.</strong> The last lines of its log are shown below.",
                    bad=True)
        data_dir = st.text_input(
            "Data folder (CIVICPULSE_DATA_DIR)", value=ml_scheduler.default_data_dir(configuration),
            key="ml_schedule_data_dir",
            help="Folder that holds the processed CitySignal data the forecasting pipeline reads.",
        )
        ready = configuration is not None and ml_scheduler.has_data(data_dir, configuration)
        if not ready:
            st.caption(f"⚠ {ml_scheduler.data_file(configuration)} was not found in this folder."
                       if configuration else "⚠ Run the forecasting pipeline once so the registry has a scope.")
        if st.button("▶ Turn on scheduled monitoring", key="ml_schedule_start", type="primary", disabled=not ready):
            action = "start"

    if action:
        try:
            if action == "start":
                ml_scheduler.start(registry, data_dir)
            else:
                ml_scheduler.stop(registry)
        except Exception as error:
            _notice(f"<strong>Could not {action} scheduled monitoring:</strong> {escape(type(error).__name__)}: "
                    f"{escape(str(error))}", bad=True)
        else:
            st.rerun()

    if info.get("log_tail"):
        with st.expander("Scheduler log (last lines)", expanded=state in ("failed", "stalled")):
            st.code(info["log_tail"], language=None)
    st.caption(f"Log file: {info['log_file']}")


def _tab_health(snap: dict[str, Any]) -> None:
    _section(
        "Model Health",
        "Is the production model still trustworthy?",
        "Current version, recent accuracy, drift and deterioration signals, and the evaluation history "
        "recorded in the model registry.",
    )
    registry = snap.get("registry")
    selection = snap.get("selection")
    if not registry:
        _empty("No model registry was found.", "A registry is created by the first forecasting run.",
               "python .\\run_citysignal_forecasting_pipepline.py")
        return

    checks = health_checks(snap)
    st.html('<div class="ml-checks">' + "".join(_check(*c) for c in checks) + "</div>")

    active = registry.get("active")
    sel_results = (selection or {}).get("results", {})
    if active:
        metrics = active.get("metrics") or {}
        test = sel_results.get("test_metrics") or {} if sel_results.get("model_version") == active["version_id"] else {}
        _kpis([
            ("Current Model", mlm.active_model_name(registry), active["version_id"], NAVY, "#EEF2F8"),
            ("Validation MAE", _num((metrics.get("mae") or {}).get("mean")),
             f"± {_num((metrics.get('mae') or {}).get('std'))} across windows", BLUE, "#F0F5FF"),
            ("Validation sMAPE", _pct((metrics.get("smape") or {}).get("mean")),
             f"± {_num((metrics.get('smape') or {}).get('std'), 1)} points", GOLD, "#FFFAEC"),
            ("Holdout sMAPE", _pct(test.get("smape")),
             f"MAE {_num(test.get('mae'))} on unseen months" if test else "no holdout for this version", GREEN, "#EDF9F4"),
        ])
        method = active.get("method")
        if method or active.get("source"):
            with st.expander("How this model works"):
                lines = []
                if method and method.get("summary"):
                    lines.append(method["summary"])
                if active.get("generator"):
                    lines.append(f"Algorithm written by the local LLM **{active['generator']}** (Ollama) and "
                                 "accepted only after passing the same validation as the built-in models.")
                if method and method.get("parameters"):
                    lines.append("Settings in the code: " + ", ".join(
                        f"`{k} = {v:g}`" for k, v in method["parameters"].items()))
                st.markdown("\n\n".join(lines) or "No description could be derived from the saved code.")
                if active.get("source"):
                    st.code(active["source"], language="python")

    st.markdown("**Performance over time**")
    windows = ((sel_results.get("models") or {}).get(sel_results.get("selected_model")) or {}).get("windows") or []
    perf = [
        {"period": f"Validation {i}: {_month(w.get('start'))}–{_month(w.get('end'))}", "order": i,
         "mae": w.get("mae"), "smape": w.get("smape"), "kind": "Validation window"}
        for i, w in enumerate(windows, start=1)
    ]
    test = sel_results.get("test_metrics") or {}
    if test:
        period = sel_results.get("test_period") or {}
        perf.append({"period": f"Holdout: {_month(period.get('start'))}–{_month(period.get('end'))}",
                     "order": len(perf) + 1, "mae": test.get("mae"), "smape": test.get("smape"), "kind": "Final holdout"})
    scored = registry["forecasts"]
    done = scored[scored["evaluated"] == 1] if not scored.empty else scored
    if not done.empty:
        for target, frame in done.groupby("target_timestamp"):
            perf.append({"period": f"Live: {_month(target)}", "order": len(perf) + 1,
                         "mae": frame["absolute_error"].mean(),
                         "smape": float((2 * frame["absolute_error"] / (frame["actual"].abs() + frame["prediction"].abs())).mean() * 100),
                         "kind": "Live forecast"})
    if perf:
        perf_df = pd.DataFrame(perf)
        chart = alt.Chart(perf_df).mark_bar(cornerRadiusEnd=4).encode(
            x=alt.X("period:N", sort=alt.EncodingSortField("order"), title=None, axis=_axis(labelAngle=0, labelLimit=220)),
            y=alt.Y("smape:Q", title="Average % miss (sMAPE)", axis=_axis()),
            color=alt.Color("kind:N", scale=alt.Scale(domain=["Validation window", "Final holdout", "Live forecast"],
                            range=[MUTED, GREEN, BLUE]), legend=alt.Legend(title=None, orient="top")),
            tooltip=[alt.Tooltip("period:N", title="Period"), alt.Tooltip("mae:Q", title="MAE", format=",.0f"),
                     alt.Tooltip("smape:Q", title="sMAPE %", format=".1f")],
        ).properties(height=280)
        _chart(chart)
        st.caption("Each bar is one evaluation of the selected model, oldest first. Live forecasts appear here "
                   "once their target months have actual values.")
    else:
        st.caption("No per-period evaluation results are stored for the current model.")

    _deterioration(snap, registry)
    _scheduler_panel(registry)

    with st.expander("Evaluation history (registry runs)"):
        runs = pd.DataFrame(registry["runs"])
        if runs.empty:
            st.caption("No runs recorded.")
        else:
            runs = runs.sort_values("started_at", ascending=False)
            runs["started"] = runs["started_at"].map(_when)
            runs["model"] = runs["deployed_model"].map(mlm.model_label)
            st.dataframe(
                runs[["started", "run_id", "status", "model", "version_id", "error"]],
                hide_index=True, width="stretch",
                column_config={"started": "Started", "run_id": "Run", "status": "Status", "model": "Model",
                               "version_id": "Version", "error": st.column_config.TextColumn("Error", width="large")},
            )
            st.caption(f"Registry: {mlm.scope_label(registry.get('configuration'))} · "
                       f"{(runs['status'] == 'complete').sum()} complete, {(runs['status'] != 'complete').sum()} failed or unreliable.")
    with st.expander("Model versions & lifecycle events"):
        versions = pd.DataFrame(registry["versions"])
        if not versions.empty:
            versions["created"] = versions["created_at"].map(_when)
            versions["active"] = versions["active"].map(lambda a: "Active" if a else "")
            versions["validation MAE"] = versions["metrics"].map(lambda m: (m.get("mae") or {}).get("mean"))
            st.dataframe(versions[["created", "version_id", "model_name", "active", "validation MAE"]],
                         hide_index=True, width="stretch",
                         column_config={"validation MAE": st.column_config.NumberColumn(format="%,.0f")})
        events = pd.DataFrame(registry["events"])
        if not events.empty:
            events["when"] = events["occurred_at"].map(_when)
            events["detail"] = events["details"].map(
                lambda d: d.get("error") or d.get("reason") or d.get("model") or "")
            st.dataframe(events.sort_values("occurred_at", ascending=False)[["when", "event_type", "version_id", "detail"]],
                         hide_index=True, width="stretch",
                         column_config={"when": "When", "event_type": "Event", "version_id": "Version",
                                        "detail": st.column_config.TextColumn("Detail", width="large")})


# ------------------------------------------------------------
# Page
# ------------------------------------------------------------

def _hero(snap: dict[str, Any]) -> None:
    registry = snap.get("registry") or {}
    active = registry.get("active")
    forecast = snap.get("forecast")
    checks = health_checks(snap) if snap.get("root_exists") else []
    alerts = sum(1 for status, *_ in checks if status == "alert")
    status_text = "No outputs" if not checks else ("Attention needed" if alerts else "No active alerts")
    dot = "#9FB6D6" if not checks else ("#F27B92" if alerts else "#3FD3A5")
    st.html(f"""
<div class="ml-hero">
<div class="ml-hero-main">
<div class="ml-eyebrow">CitySignal | Stage 3 · Model Intelligence</div>
<div class="ml-hero-title">ML Monitoring</div>
<p class="ml-hero-text">
See which forecasting model CitySignal relies on and why it was chosen, what it expects
for upcoming service demand, where trends and unusual months are emerging, and whether
the model is still accurate enough to trust.
</p>
<div class="ml-hero-tags">
<span class="ml-hero-tag"><span class="ml-tag-dot"></span>Model Performance</span>
<span class="ml-hero-tag"><span class="ml-tag-dot"></span>Demand Forecasts</span>
<span class="ml-hero-tag"><span class="ml-tag-dot"></span>Trends &amp; Anomalies</span>
</div>
</div>
<div class="ml-hero-side">
<div class="ml-snap-title"><span class="ml-live-dot" style="--d:{dot}"></span>Model Status</div>
<div class="ml-snap-row"><span>Health</span><b>{escape(status_text)}</b></div>
<div class="ml-snap-row"><span>Active model</span><b>{escape(mlm.active_model_name(registry))}</b></div>
<div class="ml-snap-row"><span>Scope</span><b>{escape(mlm.scope_label(registry.get('configuration')) if registry else '—')}</b></div>
<div class="ml-snap-row"><span>Latest forecast</span><b>{escape(_when(forecast['time']) if forecast else '—')}</b></div>
</div>
</div>
""")


def _sources(snap: dict[str, Any]) -> None:
    items = []
    for key, label in (("selection", "Model selection"), ("forecast", "Forecast"), ("multilevel", "Multi-level forecast")):
        run = snap.get(key)
        items.append(f"<b>{label}:</b> " + (f"<code>{escape(run['run_id'])}</code> · {escape(_when(run['time']))}" if run else "none saved"))
    detection = snap.get("trend_anomaly")
    items.append("<b>Trend / anomaly detection:</b> " + (
        f"<code>{escape(detection['run_id'])}</code> · {escape(_when(detection['time']))}" if detection else "not run yet"))
    registry = snap.get("registry")
    items.append("<b>Registry:</b> " + (escape(mlm.scope_label(registry.get("configuration"))) if registry else "none"))
    st.html('<div class="ml-sources">Showing the latest output of each kind for the selected scope. ' + " &nbsp;·&nbsp; ".join(items) + "</div>")


def _scope_picker(snap: dict[str, Any]) -> None:
    """Which forecast scope the page shows; each scope has its own models and scores."""
    scopes = snap.get("scopes") or []
    if not scopes:
        return
    keys = [item["key"] for item in scopes]
    labels = {item["key"]: item["label"] for item in scopes}
    current = snap.get("scope") if snap.get("scope") in keys else keys[0]
    if st.session_state.get("ml_scope") not in keys:
        st.session_state["ml_scope"] = current
    st.selectbox(
        "Forecast scope",
        keys,
        format_func=lambda key: labels.get(key, key),
        key="ml_scope",
        help="Each scope (citywide, one agency, backlog …) has its own models, registry and scored "
             "forecasts. Model Selection, Forecasting and Model Health show the chosen scope; "
             "multi-level forecasts and trend/anomaly scans cover all groups.",
        disabled=len(keys) == 1,
    )


def render() -> None:
    st.markdown(ML_CSS, unsafe_allow_html=True)
    root = str(mlm.ML_OUTPUTS_DIR)
    try:
        with st.spinner("Loading ML outputs…"):
            snap = _load(root, st.session_state.get("ml_scope"))
    except Exception as error:  # Corrupt files must not take down the rest of the app.
        _hero({"root_exists": False})
        _notice(f"<strong>ML outputs could not be read:</strong> {escape(type(error).__name__)}: {escape(str(error))}", bad=True)
        return

    _hero(snap)
    if _job_controls():
        _load.clear()
        snap = _load(root, st.session_state.get("ml_scope"))
    if not snap.get("root_exists"):
        _empty(
            "ML outputs folder not found.",
            f"Expected it at {root}. Set CITYSIGNAL_ML_OUTPUTS to point at the ml_outputs folder, "
            "or run the forecasting pipeline to create it.",
            "python .\\run_citysignal_forecasting_pipepline.py",
        )
        return
    _scope_picker(snap)
    sources_col, refresh_col = st.columns([6, 1])
    with sources_col:
        _sources(snap)
    with refresh_col:
        if st.button("↻ Refresh", key="ml_refresh", width="stretch", help="Reload the ML output files"):
            _load.clear()
            st.rerun()

    tabs = st.tabs(["Model Selection", "Forecasting", "Trend Prediction", "Anomaly Detection", "Model Health"])
    for tab, renderer in zip(tabs, (_tab_selection, _tab_forecasting, _tab_trends, _tab_anomalies, _tab_health)):
        with tab:
            try:
                renderer(snap)
            except Exception as error:
                _notice(f"<strong>This section could not be displayed:</strong> "
                        f"{escape(type(error).__name__)}: {escape(str(error))}", bad=True)

    st.html("""
<div class="ml-footnote">
<strong>Governance note:</strong> this stage reads saved ML outputs (run results, experiment logs and
the model registry). It does not retrain models or change the active version itself; the only control is the
scheduled-monitoring switch, which starts or stops the forecasting pipeline's own scheduler. It shows no agent case
decisions or management actions. Forecasts and detections are decision support, not automatic triggers.
</div>
""")
