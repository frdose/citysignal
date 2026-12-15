"""Downloads for the agent's finished work: a readable report (HTML) and all files of the run (ZIP).

The report gives the agent's explanation and the figures behind it; file paths and checksums stay in the ZIP. It opens in any browser and prints to PDF, so it needs no extra package. Every value comes from the action,
its execution log and the files the agent recorded there; nothing is recalculated.
"""
from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from html import escape
from pathlib import Path, PureWindowsPath

from action_agent import action_detail as ad
from action_agent import executor as ex
from action_agent import timefmt
from action_agent.action_agent import METRIC_LABELS

RESULT_LABELS = {'COMPLETED': 'Completed', 'RETRY': 'Will try again', 'BLOCKED': 'Blocked: needs a manager'}
# How the scan's classifications read in a report; any other classification is a flagged pattern.
STATUS = {'normal': 'Within the normal range', 'insufficient_history': 'Not judged: not enough history',
          'small_sample': 'Not judged: too few records'}
PUBLISHED_PROBLEMS = ex.ROOT / 'problem_detection' / 'problem_detection_outputs'
STYLE = ('body{font:15px/1.6 Segoe UI,Arial,sans-serif;color:#1B1F27;max-width:820px;margin:32px auto;padding:0 20px}'
         'h1{color:#13294B;font-size:24px;margin-bottom:4px}h2{color:#13294B;font-size:17px;margin-top:26px}'
         'table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #D8DEE8;padding:7px 8px;'
         'text-align:left;vertical-align:top}th{width:190px;color:#525D6F;font-weight:600}.note{color:#525D6F;'
         'font-size:13px}.result{background:#FFF9E8;border-left:4px solid #F2B705;padding:10px 14px}'
         '.ai{background:#F3F7FD;border-left:4px solid #3978D7;padding:10px 14px}h3{font-size:15px;margin:20px 0 4px}'
         '.ok,.flag,.unknown{font-size:12px;padding:2px 10px;border-radius:99px;margin-left:6px;background:#DDF5EA;color:#087C61}'
         '.flag{background:#FDECEC;color:#B42318}.unknown{background:#EDF0F5;color:#525D6F}.figures{font-size:13px}.figures th{width:auto}')


def local_path(path):
    """A path recorded by the agent, or the same file in this copy of the project. None when it is not there."""
    if not path:
        return None
    candidates = [Path(path)]
    parts = PureWindowsPath(str(path)).parts
    for folder in ('action_agent', 'ml'):   # the project may have been copied from another computer
        if folder in parts:
            last = len(parts) - 1 - parts[::-1].index(folder)
            candidates.append(ex.ROOT.joinpath(*parts[last:]))
    for candidate in candidates:
        found = candidate.resolve()
        if found.exists():
            return found
    return None


def read_output(event, name):
    path = local_path((event.get('outputs') or {}).get(name))
    try:
        return json.loads(path.read_text(encoding='utf-8')) if path else None
    except (OSError, ValueError):
        return None


def current_signals(event, action):
    """What the agent's new scan found for this case, or None when the run made no scan report."""
    report = read_output(event, 'problems.json') or {}
    if 'problems' not in report:
        return None
    case = next((p for p in report['problems'] if p['group_id'] == action['group_id']), None)
    return [f"{METRIC_LABELS.get(s['metric'], s['metric'])}: {s['classification'].replace('_', ' ')} "
            f"({str(s['period'])[:7]})" for s in (case or {}).get('signals', [])]


def run_folder(event):
    folder = local_path((event.get('outputs') or {}).get('run_directory'))
    return folder if folder and folder.is_dir() and folder != ex.ROOT.resolve() else None


def zip_run(folder):
    """Every file the agent wrote in this run."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(p for p in folder.rglob('*') if p.is_file()):
            archive.write(path, Path(folder.name) / path.relative_to(folder))
    return buffer.getvalue()


def _table(rows):
    return '<table>' + ''.join(f'<tr><th>{escape(k)}</th><td>{escape(str(v))}</td></tr>' for k, v in rows if v) + '</table>'


def _list(items):
    return '<ul>' + ''.join(f'<li>{escape(str(i))}</li>' for i in items) + '</ul>'


def _case(report, action):
    return next((p for p in (report or {}).get('problems') or [] if p['group_id'] == action['group_id']), None)


def newest_figures(report, action):
    """[(indicator, flagged, status, month-by-month view)] for this case from the scan this run used."""
    coverage = (report or {}).get('coverage') or {}
    found = []
    for metric, label in METRIC_LABELS.items():
        path = local_path((coverage.get(f'trend:{metric}') or {}).get('path'))
        if not path:
            continue
        with path.open(encoding='utf-8', newline='') as source:
            row = next((r for r in csv.DictReader(source) if r['metric'] == metric
                        and r['group_id'] == action['group_id'] and r['latest_month']), None)
        if row:
            signal = {'metric': metric, 'classification': row['classification'], 'period': row['latest_month'],
                      'evidence_ids': ['row']}
            view = ad.signal_view(signal, {'row': {'evidence_id': 'row', 'kind': 'ml_trend', 'value': row}})
            status = STATUS.get(row['classification'], row['classification'].replace('_', ' ').capitalize())
            found.append((label[0].upper() + label[1:], row['classification'] not in STATUS, status, view))
    return found


def earlier_explanation(event, action):
    """(date, AI explanation) of this case in the newest published Problem Detection report before this work."""
    for path in sorted(PUBLISHED_PROBLEMS.glob('*/problems.json'), reverse=True):
        try:
            report = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        interpretation = (_case(report, action) or {}).get('ai_interpretation')
        if interpretation and report['generated_at_utc'] < event['occurred_at_utc']:
            return report['generated_at_utc'], interpretation
    return None


def _quote(text):
    return f'<p class="ai">{escape(text)}</p>'


def _figures(view):
    table = view['table']
    if not table:
        return ''
    head = ''.join(f'<th>{escape(c)}</th>' for c in table['columns'])
    rows = ''.join('<tr>' + ''.join(f'<td>{escape(str(v))}</td>' for v in row) + '</tr>' for row in table['rows'])
    return f'<table class="figures"><tr>{head}</tr>{rows}</table>'


def html_report(action, event, attempts=()):
    """The report of one finished agent task: result, explanation, figures, decision and next step."""
    report = read_output(event, 'problems.json')
    case, rerun = _case(report, action), event['template_id'] != 'refresh_metric'
    decision = next(iter((read_output(event, 'decisions.json') or {}).get('decisions') or []), None)
    proposed = (read_output(event, 'actions.json') or {}).get('actions') or []
    approved = f"{event['approved_by']}, {timefmt.timestamp(event['approved_at_utc'])}" \
        if event['approval_mode'] == 'HUMAN' else 'Approved automatically (low risk, every check passed)'
    out = [f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>CitySignal agent report</title>'
           f'<style>{STYLE}</style></head><body><p class="note">CitySignal agent report</p>'
           f'<h1>{escape(action["final_title"])}</h1>',
           f'<p class="result"><strong>{RESULT_LABELS[event["event"]]}.</strong> {escape(event["note"])}</p>',
           _table([('Case', action['scope_label']), ('Approved by', approved),
                   ('Finished', timefmt.timestamp(event['occurred_at_utc']))])]

    out.append('<h2>Why this was done</h2>')
    if action.get('agent_reasoning'):
        out.append(f'<p>The decision was <strong>{escape(action["decision"].replace("_", " ").lower())}</strong> '
                   f'({escape(action["risk_level"].lower())} risk). The Decision Agent\'s reason:</p>'
                   + _quote(action['agent_reasoning']))
    facts = action.get('decision_evidence_facts') or action.get('evidence_facts') or []
    if facts:
        out.append('<p>The figures at that time:</p>' + _list(facts))

    out.append('<h2>The agent\'s explanation</h2>')
    uncertainties = []
    interpretation = (case or {}).get('ai_interpretation')
    if interpretation:
        out.append(_quote(interpretation['interpretation']))
        uncertainties += interpretation.get('uncertainties') or []
    else:
        if report is not None and case is None:
            out.append('<p>There is no new AI explanation, because the newest evidence shows no problem to explain for '
                       'this case. The figures below show why.</p>')
        elif not rerun:
            out.append('<p>A data refresh only updates and checks the figures. The AI model writes a new explanation '
                       'when the decision is re-run.</p>')
        else:
            out.append('<p>No new AI explanation is available for this run.</p>')
        earlier = earlier_explanation(event, action)
        if earlier:
            out.append(f'<p>Its last explanation of this case, from {escape(timefmt.timestamp(earlier[0]))}, '
                       '<strong>before</strong> this work:</p>' + _quote(earlier[1]['interpretation']))

    figures = newest_figures(report, action)
    if figures:
        out.append('<h2>What the newest figures show</h2>')
        for label, flagged, status, view in figures:
            style = 'flag' if flagged else 'ok' if status == STATUS['normal'] else 'unknown'
            out.append(f'<h3>{escape(label)} <span class="{style}">{escape(status)}</span></h3>'
                       f'<p>{escape(" ".join(view["observed"]))}</p>' + _figures(view))

    if decision:
        reasoning = decision.get('agent_reasoning') or {}
        out.append('<h2>New decision</h2><p><strong>'
                   f'{escape(str(decision.get("decision")).replace("_", " ").capitalize())}</strong> '
                   f'({escape(str(decision.get("risk_level")).lower())} risk). The Decision Agent\'s reason:</p>'
                   + _quote(reasoning.get('text') or 'Not recorded'))
        uncertainties += reasoning.get('uncertainties') or []

    out.append('<h2>What happens next</h2>')
    if proposed:
        out.append('<p>The agent proposed these actions. They go through the same approval as any other action.</p><ul>'
                   + ''.join(f'<li><strong>{escape(a["title"])}</strong> ({escape(a["risk_level"].lower())} risk)'
                             f'<br>{escape(a.get("description") or "")}</li>' for a in proposed) + '</ul>')
    elif event['event'] == 'BLOCKED':
        out.append('<p>A manager needs to decide how to continue.</p>')
    elif event['event'] == 'RETRY':
        out.append('<p>The agent tries again later.</p>')
    elif report is not None and case is None:
        out.append('<p>No new decision or action was needed. The case is flagged again if a later scan finds a '
                   'problem.</p>')
    else:
        out.append('<p>The refreshed figures are ready for a new decision on this case.</p>')

    limits = list(dict.fromkeys(uncertainties + ((case or {}).get('limitations') or [])))
    if limits:
        out.append('<h2>Uncertainties and limits</h2>' + _list(re.sub(r' \(message m_\w+\)', '', x) for x in limits))
    earlier_attempts = [e for e in attempts if e['event'] != 'STARTED' and e['event_id'] < event['event_id']]
    if earlier_attempts:
        out.append('<h2>Earlier attempts</h2>' + _list(
            f"{timefmt.timestamp(e['occurred_at_utc'])}: {RESULT_LABELS[e['event']]}. {e['note']}"
            for e in earlier_attempts))
    out.append('<p class="note">Text with a blue line was written by the local AI model (Qwen3 8B) and needs review; if it '
               'differs from the figures, rely on the figures. This report shows what the newest evidence says. It does '
               f'not prove that an intervention worked or what caused a change. Run {escape(event["execution_run"])}.</p>'
               '</body></html>')
    return ''.join(out)
