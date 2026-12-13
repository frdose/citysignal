"""Explicitly saved What-if scenarios (one JSON file per reviewer), the only input to the PDF appendix.

Only scenario parameters and metadata are stored, never results: results are re-simulated from the current
data whenever they are shown or reported, and the data month at save time is kept so a change is visible.
Stored separately from the action tracker (no database change). Files are written atomically.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

STORE = Path(__file__).with_name('saved_scenarios')
MAX_SAVED = 20


def _owner_file(owner):
    slug = re.sub(r'[^a-z0-9]+', '_', str(owner or 'shared').strip().lower()).strip('_') or 'shared'
    return STORE / f'{slug}.json'


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _clean_params(params):
    out = {}
    for key, value in (params or {}).items():
        if key.startswith('_') or value in (None, 0, 0.0, '', False):
            continue
        out[key] = list(value) if isinstance(value, tuple) else value
    return out


def list_saved(owner):
    path = _owner_file(owner)
    if not path.exists():
        return []
    with path.open(encoding='utf-8') as stream:
        data = json.load(stream)
    return sorted(data.get('scenarios', []), key=lambda s: s['modified_at_utc'], reverse=True)


def _write(owner, scenarios):
    STORE.mkdir(parents=True, exist_ok=True)
    path = _owner_file(owner)
    fd, tmp = tempfile.mkstemp(dir=STORE, suffix='.tmp')
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        json.dump({'owner': owner or 'shared', 'scenarios': scenarios}, stream, indent=2)
    os.replace(tmp, path)


def save(owner, name, service, areas, horizon, params, data_through, now=None):
    """Create a scenario, or update the one with the same name (keeps its created time)."""
    name = str(name or '').strip()
    if not name:
        raise ValueError('A saved scenario needs a name.')
    now = now or _now()
    scenarios = list_saved(owner)
    existing = next((s for s in scenarios if s['name'].lower() == name.lower()), None)
    record = {'name': name, 'service': service, 'areas': list(areas or []), 'horizon': int(horizon),
              'params': _clean_params(params), 'data_through_at_save': data_through,
              'created_at_utc': existing['created_at_utc'] if existing else now, 'modified_at_utc': now}
    scenarios = [s for s in scenarios if s is not existing]
    if len(scenarios) >= MAX_SAVED:
        raise ValueError(f'At most {MAX_SAVED} saved scenarios; delete one first.')
    scenarios.append(record)
    _write(owner, scenarios)
    return record


def delete(owner, name):
    scenarios = list_saved(owner)
    kept = [s for s in scenarios if s['name'].lower() != str(name).lower()]
    if len(kept) == len(scenarios):
        return False
    _write(owner, kept)
    return True


def rerun(city, record):
    """Re-simulate a saved scenario from the current data; the result carries the saved metadata."""
    from intelligence import scenario
    params = dict(record['params'])
    if isinstance(params.get('reallocate'), list):
        params['reallocate'] = tuple(params['reallocate'])
    result = scenario.simulate(city, record['service'], record['areas'] or None, record['horizon'], params,
                               name=record['name'])
    result['saved'] = {k: record[k] for k in ('created_at_utc', 'modified_at_utc', 'data_through_at_save')}
    result['saved']['data_changed'] = record.get('data_through_at_save') != city.latest_complete_month
    return result
