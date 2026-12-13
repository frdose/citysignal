"""Operational datasets used to verify proposed interventions (budget, facilities).

Reads the processed CitySignal_Data files produced by the ingestion pipeline. Every value
returned carries its provenance (file, columns, fiscal year) so the Action Agent can label
it as *verified* (read from a dataset) or *calculated* (derived from verified values).

Nothing here estimates intervention costs or invents availability. When a file or column
is missing, the result says so and the caller treats the information as missing.
"""
from __future__ import annotations

import csv
import os
from functools import lru_cache
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

BUDGET_FILE = 'processed/budget/expense_budget_core_2024_2026_processed.csv'
FACILITY_CONTEXT_FILE = 'processed/facilities/facilities_core_agency_borough_context.csv'
FACILITY_DETAIL_FILE = 'processed/facilities/facilities_processed.csv'

BUDGET_COLUMNS = {'fiscal_year', 'publication_date', 'citysignal_agency', 'budget_service_type',
                  'current_modified_budget_amount', 'current_modified_budget_position',
                  'current_modified_budget_number_of_contracts', 'adopted_budget_amount'}
FACILITY_CONTEXT_COLUMNS = {'citysignal_agency', 'borough_analysis', 'facility_count', 'valid_geo_facilities',
                            'usable_capacity_facilities'}
FACILITY_DETAIL_COLUMNS = {'citysignal_agency', 'borough_analysis', 'facgroup', 'facsubgrp', 'factype'}
PERSONAL_SERVICE = 'Personal Service'


def data_root():
    """Same resolution as config/data_paths.py and system/app.py."""
    configured = os.environ.get('CITYSIGNAL_DATA_ROOT') or os.environ.get('CIVICPULSE_DATA_DIR')
    return Path(configured) if configured else PROJECT_ROOT.parent / 'CitySignal_Data'


def _number(value):
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def _read_csv(path, required):
    """Rows of a CSV file, or an explanation of why it cannot be used."""
    if not path.exists():
        return None, f'{path.name} not found in {path.parent}'
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        missing = sorted(required - set(reader.fieldnames or []))
        if missing:
            return None, f'{path.name} is missing columns: {", ".join(missing)}'
        return list(reader), None


class OperationalData:
    """Budget and facility facts for one CitySignal_Data folder. Loaded once, read-only."""

    def __init__(self, root=None):
        self.root = Path(root) if root else data_root()

    # ------------------------------------------------------------------ budget
    @lru_cache(maxsize=None)
    def _budget(self):
        rows, problem = _read_csv(self.root / BUDGET_FILE, BUDGET_COLUMNS)
        if problem:
            return {}, problem
        totals = {}
        for row in rows:
            agency = (row['citysignal_agency'] or '').strip().upper()
            year = _number(row['fiscal_year'])
            amount = _number(row['current_modified_budget_amount'])
            positions = _number(row['current_modified_budget_position'])
            contracts = _number(row['current_modified_budget_number_of_contracts'])
            if not agency or year is None or amount is None:
                continue
            entry = totals.setdefault((agency, int(year)), {
                'agency': agency, 'fiscal_year': int(year), 'publication_date': row['publication_date'],
                'budget_lines': 0, 'current_modified_budget': 0.0, 'personal_service_budget': 0.0,
                'other_than_personal_service_budget': 0.0, 'budgeted_positions': 0.0, 'contracts': 0.0})
            entry['budget_lines'] += 1
            entry['current_modified_budget'] += amount
            if row['budget_service_type'] == PERSONAL_SERVICE:
                entry['personal_service_budget'] += amount
                entry['budgeted_positions'] += positions or 0
            else:
                entry['other_than_personal_service_budget'] += amount
            entry['contracts'] += contracts or 0
        return totals, None

    def budget_context(self, agency, fiscal_year=None):
        """Agency budget for the latest (or a given) fiscal year in the data.

        Returns verified totals and one calculated value, the personal-service budget per budgeted
        position. These are budget appropriations (context), not money available for interventions."""
        totals, problem = self._budget()
        source = str(Path(BUDGET_FILE))
        if problem:
            return {'available': False, 'reason': problem, 'source': source}
        agency = (agency or '').upper()
        years = sorted(y for a, y in totals if a == agency)
        if not years:
            return {'available': False, 'reason': f'No budget lines for agency {agency or "(none)"} in {source}',
                    'source': source}
        year = fiscal_year if fiscal_year in years else years[-1]
        entry = dict(totals[(agency, year)])
        per_position = (entry['personal_service_budget'] / entry['budgeted_positions']
                        if entry['budgeted_positions'] > 0 else None)
        entry.update({
            'available': True, 'source': source, 'fiscal_years_in_data': years,
            'personal_service_cost_per_position': per_position,
            'columns': 'current_modified_budget_amount, current_modified_budget_position, budget_service_type',
            'note': 'NYC expense budget (current modified). Budget context only: appropriations, not actual '
                    'spending and not funds reserved for CitySignal interventions.'})
        return entry

    # ------------------------------------------------------------------ facilities
    @lru_cache(maxsize=None)
    def _facility_context(self):
        rows, problem = _read_csv(self.root / FACILITY_CONTEXT_FILE, FACILITY_CONTEXT_COLUMNS)
        if problem:
            return {}, problem
        table = {}
        for row in rows:
            key = ((row['citysignal_agency'] or '').upper(), (row['borough_analysis'] or '').upper())
            table[key] = {name: int(_number(row[name]) or 0) for name in
                          ('facility_count', 'valid_geo_facilities', 'usable_capacity_facilities')}
        return table, None

    @lru_cache(maxsize=None)
    def _facility_types(self):
        """Optional detail: facility counts by type, only when the full facilities file is present."""
        rows, problem = _read_csv(self.root / FACILITY_DETAIL_FILE, FACILITY_DETAIL_COLUMNS)
        if problem:
            return None, problem
        counts = {}
        for row in rows:
            agency = (row['citysignal_agency'] or '').upper()
            if not agency:
                continue
            borough = (row['borough_analysis'] or '').upper()
            for level in ('facgroup', 'facsubgrp', 'factype'):
                value = (row[level] or '').strip().upper()
                if value:
                    key = (agency, borough, value)
                    counts[key] = counts.get(key, 0) + 1
        return counts, None

    def facilities_in(self, agency, borough):
        """Facility counts for an agency, in one borough or across all boroughs (borough None)."""
        table, problem = self._facility_context()
        source = str(Path(FACILITY_CONTEXT_FILE))
        if problem:
            return {'available': False, 'reason': problem, 'source': source}
        agency = (agency or '').upper()
        rows = {b: v for (a, b), v in table.items() if a == agency}
        if not rows:
            return {'available': False, 'source': source,
                    'reason': f'{agency or "(no agency)"} has no facilities in the core facility mapping '
                              f'({source} covers {", ".join(sorted({a for a, _ in table}))})'}
        if borough:
            counts = rows.get(borough.upper(), {'facility_count': 0, 'valid_geo_facilities': 0,
                                                'usable_capacity_facilities': 0})
        else:
            counts = {k: sum(v[k] for v in rows.values()) for k in
                      ('facility_count', 'valid_geo_facilities', 'usable_capacity_facilities')}
        return {'available': True, 'source': source, 'agency': agency, 'borough': borough or 'ALL BOROUGHS',
                **counts, 'note': 'NYC Facilities Database (FacDB) mapped to CitySignal core agencies. '
                                  'Counts of facilities, not their spare capacity.'}

    def facility_type_count(self, agency, borough, facility_type):
        counts, problem = self._facility_types()
        if counts is None:
            return None, problem
        agency, facility_type = (agency or '').upper(), facility_type.strip().upper()
        if borough:
            return counts.get((agency, borough.upper(), facility_type), 0), None
        return sum(v for (a, _, t), v in counts.items() if a == agency and t == facility_type), None

    def status(self):
        """Which datasets are usable, for the settings panel and the CLI."""
        _, budget_problem = self._budget()
        _, facility_problem = self._facility_context()
        types, type_problem = self._facility_types()
        return {
            'data_root': str(self.root),
            'budget': {'file': BUDGET_FILE, 'usable': budget_problem is None, 'problem': budget_problem},
            'facility_context': {'file': FACILITY_CONTEXT_FILE, 'usable': facility_problem is None,
                                 'problem': facility_problem},
            'facility_types': {'file': FACILITY_DETAIL_FILE, 'usable': types is not None, 'problem': type_problem},
            'resources': {'file': None, 'usable': False,
                          'problem': 'No staff, crew or equipment dataset exists in CitySignal_Data; budgeted '
                                     'positions are the only resource evidence.'},
        }
