"""Read-only access to the city data and CitySignal outputs shared by the intelligence features.

Nothing here writes to the data folder, the analytical outputs or the action tracking database:
CSV files are opened for reading, and the tracker is opened with SQLite's read-only mode.

CitySignal covers New York City. cities.json describes the city's sources; the city parameter is kept so
another city could be configured later, but none is today.

Request-level data rules (enforced here and relied on by every feature, export and report):
 1. The deduplicated request-level records are a separate short-window dataset. They are never added to
    monthly totals and never used to fill monthly figures.
 2. ZIP codes, service and borough labels are normalised before grouping or joining; the original values
    are kept as zip_raw, service_raw and area_raw.
 3. Every request counts in service and borough totals; only geographic analysis drops records without
    valid coordinates (inside the NYC bounding box).
 4. Requests the agency marked as duplicates (resolution text) stay in the data and in totals, and are
    excluded only from repeat-location calculations.
 5. Other matches are "possible repeat reports", never confirmed duplicates (NYC 311 has no such field).
 6. Missing and partial days are reported, never read as a drop in demand.
 7. Partial monthly records (e.g. October 2026) are kept apart and never used in full-month comparisons.
"""
from __future__ import annotations

import csv
import glob
import json
import os
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CITIES_FILE = Path(__file__).with_name('cities.json')

SERVICE_LABELS = {'DAMAGED TREE': 'Damaged Tree', 'ILLEGAL PARKING': 'Illegal Parking',
                  'HEAT/HOT WATER': 'Heat/Hot Water', 'MISSED COLLECTION': 'Missed Collection',
                  'STREET CONDITION': 'Street Condition'}
AGENCY_LABELS = {'DPR': 'NYC Parks (DPR)', 'NYPD': 'NYPD', 'HPD': 'Housing Preservation and Development (HPD)',
                 'DSNY': 'Department of Sanitation (DSNY)', 'DOT': 'Department of Transportation (DOT)'}
AREA_LABELS = {'BRONX': 'Bronx', 'BROOKLYN': 'Brooklyn', 'MANHATTAN': 'Manhattan', 'QUEENS': 'Queens',
               'STATEN ISLAND': 'Staten Island', 'UNSPECIFIED': 'Unspecified borough'}
UNSPECIFIED = 'UNSPECIFIED'
PARTIAL_MONTH_SHARE = 0.5   # a trailing month with under half the usual requests is treated as incomplete
PARTIAL_DAY_SHARE = 0.5     # a day with under half the median daily requests is a partial day
NYC_BOUNDS = {'lat': (40.477, 40.917), 'lon': (-74.259, -73.700)}   # NYC bounding box
REPEAT_DECIMALS = 4         # ~10 m: coordinates rounded to 4 decimal places for repeat matching
AGENCY_DUPLICATE_TEXT = 'duplicate'


def normalise_zip(value):
    """'10009.0' / ' 10009 ' / '10009-1234' -> '10009'; anything that is not 5 digits -> ''."""
    text = str(value or '').strip().split('.')[0].split('-')[0]
    return text if len(text) == 5 and text.isdigit() else ''


def normalise_service(value):
    return str(value or '').strip().upper()


def normalise_area(value):
    text = str(value or '').strip().upper()
    return UNSPECIFIED if text in ('', 'UNSPECIFIED', 'UNKNOWN') else text


def _extract_stamp(path):
    """The extraction timestamp at the end of an incremental file name (…_20261009T230331Z_processed.csv)."""
    parts = Path(path).stem.split('_')
    return parts[-2] if len(parts) >= 2 else ''


class CityNotAvailable(Exception):
    def __init__(self, city_id, config):
        self.city_id, self.config = city_id, config
        super().__init__(config.get('reason') or f'{city_id} data is not configured')


def load_cities():
    with CITIES_FILE.open(encoding='utf-8') as stream:
        return json.load(stream)


def data_root():
    """Same convention as config/data_paths.py: CIVICPULSE_DATA_DIR, else the sibling CitySignal_Data folder."""
    configured = os.environ.get('CIVICPULSE_DATA_DIR')
    return Path(configured) if configured else PROJECT_ROOT.parent / 'CitySignal_Data'


def service_label(code):
    return SERVICE_LABELS.get(code, str(code).title())


def area_label(code):
    return AREA_LABELS.get(code, str(code).title()) if code else 'Citywide'


def scope_label(service=None, area=None):
    what = f'{service_label(service)} requests' if service else 'All core services'
    place = 'the Bronx' if area == 'BRONX' else area_label(area)
    return f'{what} in {place}' if area else f'{what}, citywide'


def month_label(ym, short=False):
    year, month = int(ym[:4]), int(ym[5:7])
    names = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
             'November', 'December')
    return f'{names[month - 1][:3] if short else names[month - 1]} {year}'


def add_months(ym, n):
    year, month = int(ym[:4]), int(ym[5:7]) - 1 + n
    return f'{year + month // 12:04d}-{month % 12 + 1:02d}'


def _int(value):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _read(path):
    with open(path, encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


@dataclass
class CityData:
    city_id: str
    config: dict
    root: Path
    flow: dict = field(default_factory=dict)          # (service, area) -> month -> {opened, closed, open_end}
    service: dict = field(default_factory=dict)       # (service, area) -> month -> {requests, avg_hours, closure_rate}
    satisfaction: dict = field(default_factory=dict)  # (service, area) -> month -> {responses, satisfied}
    agency_of: dict = field(default_factory=dict)
    months: list = field(default_factory=list)
    complete_months: list = field(default_factory=list)
    partial_months: list = field(default_factory=list)
    sources: dict = field(default_factory=dict)
    _recent: list = None
    _recent_files: list = None
    _recent_rows_read: int = 0
    _recent_multi: int = 0

    # ------------------------------------------------------------------ catalogue
    @property
    def name(self):
        return self.config['name']

    def services(self):
        return sorted({s for s, _ in self.flow})

    def areas(self, include_unspecified=False):
        return sorted({a for _, a in self.flow if include_unspecified or a != UNSPECIFIED})

    @property
    def latest_complete_month(self):
        return self.complete_months[-1] if self.complete_months else None

    def _keys(self, table, service=None, area=None):
        return [k for k in table if (service is None or k[0] == service) and (area is None or k[1] == area)]

    # ------------------------------------------------------------------ series (complete months only by default)
    def flow_series(self, service=None, area=None, months=None):
        """Monthly opened, closed and open-at-month-end, summed over the scope."""
        months = months or self.complete_months
        out = {}
        for m in months:
            row = {'opened': 0, 'closed': 0, 'open_end': 0, 'groups': 0}
            for key in self._keys(self.flow, service, area):
                values = self.flow[key].get(m)
                if values:
                    for k in ('opened', 'closed', 'open_end'):
                        row[k] += values[k]
                    row['groups'] += 1
            if row['groups']:
                out[m] = row
        return out

    def resolution_series(self, service=None, area=None, months=None):
        """Request-weighted average resolution hours of requests closed so far."""
        months = months or self.complete_months
        out = {}
        for m in months:
            hours = weight = 0.0
            for key in self._keys(self.service, service, area):
                values = self.service[key].get(m)
                if values and values['avg_hours'] is not None and values['valid_n']:
                    hours += values['avg_hours'] * values['valid_n']
                    weight += values['valid_n']
            if weight:
                out[m] = {'avg_hours': hours / weight, 'closed_with_time': int(weight)}
        return out

    def satisfaction_series(self, service=None, area=None, months=None):
        months = months or self.complete_months
        out = {}
        for m in months:
            responses = satisfied = 0
            for key in self._keys(self.satisfaction, service, area):
                values = self.satisfaction[key].get(m)
                if values:
                    responses += values['responses']
                    satisfied += values['satisfied']
            if responses:
                out[m] = {'responses': responses, 'satisfied': satisfied, 'rate': satisfied / responses * 100}
        return out

    # ------------------------------------------------------------------ request-level window
    def recent_requests(self):
        """Request-level records from the incremental extracts, deduplicated by unique_key.

        A request present in several extracts keeps the copy from the latest extraction. Normalised fields
        are used for grouping (rule 2); the raw values are kept for traceability.
        """
        if self._recent is None:
            pattern = self.config['sources'].get('recent_requests_glob')
            rows, read, copies = {}, 0, defaultdict(int)
            self._recent_files = sorted(glob.glob(str(self.root / pattern)), key=_extract_stamp) if pattern else []
            for path in self._recent_files:
                for r in _read(path):
                    key = r.get('unique_key')
                    if not key:
                        continue
                    read += 1
                    copies[key] += 1
                    lat, lon = _float(r.get('latitude')), _float(r.get('longitude'))
                    valid_geo = (lat is not None and lon is not None
                                 and r.get('latitude_invalid_flag') in ('0', '', None)
                                 and r.get('longitude_invalid_flag') in ('0', '', None)
                                 and NYC_BOUNDS['lat'][0] <= lat <= NYC_BOUNDS['lat'][1]
                                 and NYC_BOUNDS['lon'][0] <= lon <= NYC_BOUNDS['lon'][1])
                    resolution = r.get('resolution_description') or ''
                    rows[key] = {'id': key, 'created': r.get('created_date', ''), 'closed': r.get('closed_date') or '',
                                 'agency': (r.get('agency') or '').strip().upper(),
                                 'service': normalise_service(r.get('complaint_type')),
                                 'service_raw': r.get('complaint_type', ''),
                                 'descriptor': r.get('descriptor', ''), 'status': r.get('status', ''),
                                 'area': normalise_area(r.get('borough')), 'area_raw': r.get('borough', ''),
                                 'zip': normalise_zip(r.get('incident_zip')), 'zip_raw': r.get('incident_zip', ''),
                                 'lat': lat if valid_geo else None, 'lon': lon if valid_geo else None,
                                 'has_coordinates': lat is not None and lon is not None,
                                 'agency_duplicate': AGENCY_DUPLICATE_TEXT in resolution.lower(),
                                 'source': Path(path).name}
            self._recent = sorted(rows.values(), key=lambda r: r['created'])
            self._recent_rows_read = read
            self._recent_multi = sum(1 for v in copies.values() if v > 1)
        return self._recent

    def recent_window(self):
        """Dates covered by the request-level extracts: gap days have no records, partial days are under half
        the median daily count (rule 6)."""
        rows = self.recent_requests()
        if not rows:
            return None
        per_day = defaultdict(int)
        for r in rows:
            per_day[r['created'][:10]] += 1
        start, end = rows[0]['created'][:10], rows[-1]['created'][:10]
        from datetime import date, timedelta
        day, last, gaps, days = date.fromisoformat(start), date.fromisoformat(end), [], []
        while day <= last:
            days.append(day.isoformat())
            if per_day.get(day.isoformat(), 0) == 0:
                gaps.append(day.isoformat())
            day += timedelta(days=1)
        typical = median(per_day.values())
        partial = sorted(d for d, n in per_day.items() if n < PARTIAL_DAY_SHARE * typical)
        return {'start': start, 'end': end, 'requests': len(rows), 'days_covered': len(per_day),
                'calendar_days': len(days), 'full_days': len(per_day) - len(partial), 'partial_days': partial,
                'gap_days': gaps, 'days': days, 'per_day': dict(sorted(per_day.items())),
                'files': [Path(p).name for p in self._recent_files]}

    def daily_counts(self, service=None, area=None):
        """[{'day', 'requests' or None, 'coverage': 'full'|'partial'|'missing'}] for the request-level window.
        Missing days carry None, never zero (rule 6)."""
        window = self.recent_window()
        if not window:
            return []
        counts = defaultdict(int)
        for r in self.recent_requests():
            if (service is None or r['service'] == service) and (area is None or r['area'] == area):
                counts[r['created'][:10]] += 1
        out = []
        for d in window['days']:
            coverage = 'missing' if d in window['gap_days'] else 'partial' if d in window['partial_days'] else 'full'
            out.append({'day': d, 'requests': None if coverage == 'missing' else counts.get(d, 0), 'coverage': coverage})
        return out

    def possible_repeat_groups(self, service=None, area=None, minimum=2):
        """Possible repeat reports (rule 5): same service, descriptor, location rounded to ~10 m and created date.
        Agency-marked duplicates are left out of the matching (rule 4); requests without valid coordinates
        cannot be matched (rule 3)."""
        groups = defaultdict(list)
        for r in self.recent_requests():
            if r['lat'] is None or r['agency_duplicate']:
                continue
            if (service is None or r['service'] == service) and (area is None or r['area'] == area):
                key = (r['service'], r['descriptor'], round(r['lat'], REPEAT_DECIMALS), round(r['lon'], REPEAT_DECIMALS),
                       r['created'][:10])
                groups[key].append(r)
        return {k: v for k, v in groups.items() if len(v) >= minimum}

    def recent_quality(self):
        """The request-level checks reported in DATA_PROVENANCE.md, recomputed from the files."""
        rows = self.recent_requests()
        if not rows:
            return None
        n = len(rows)
        with_coords = sum(1 for r in rows if r['has_coordinates'])
        valid = sum(1 for r in rows if r['lat'] is not None)
        missing_by = defaultdict(int)
        for r in rows:
            if not r['has_coordinates']:
                missing_by[(r['service'], r['area'])] += 1
        zips = [r['zip'] for r in rows if r['zip']]
        dup = [r for r in rows if r['agency_duplicate']]
        dup_by = defaultdict(int)
        for r in dup:
            dup_by[r['service']] += 1
        repeat = self.possible_repeat_groups()
        return {'rows_read': self._recent_rows_read, 'distinct_requests': n,
                'requests_in_several_files': self._recent_multi, 'extra_copies_removed': self._recent_rows_read - n,
                'with_coordinates': with_coords, 'valid_coordinates': valid, 'missing_coordinates': n - with_coords,
                'outside_nyc_or_flagged': with_coords - valid,
                'missing_coordinates_by_scope': sorted(missing_by.items(), key=lambda x: -x[1]),
                'with_zip': len(zips), 'distinct_zips': len(set(zips)),
                'unspecified_borough': sum(1 for r in rows if r['area'] == UNSPECIFIED),
                'agency_duplicates': len(dup), 'agency_duplicates_by_service': dict(dup_by),
                'possible_repeat_groups': len(repeat), 'possible_repeat_requests': sum(len(v) for v in repeat.values()),
                'window': self.recent_window()}

    def partial_month_totals(self):
        """Totals for partial trailing months, labelled partial (rule 7). Never used in comparisons."""
        out = {}
        for m in self.partial_months:
            values = self.flow_series(None, None, [m]).get(m)
            if values:
                out[m] = {**values, 'status': 'partial'}
        return out


_CACHE = {}


def _signature(paths):
    return tuple((str(p), p.stat().st_mtime, p.stat().st_size) for p in paths if p.exists())


def load_city(city_id=None, root=None):
    """Load a city's monthly data (cached until the files change)."""
    cities = load_cities()
    city_id = city_id or cities['default_city']
    config = cities['cities'].get(city_id)
    if config is None:
        raise KeyError('Unknown city: ' + str(city_id))
    if config.get('status') != 'available':
        raise CityNotAvailable(city_id, config)
    root = Path(root) if root else data_root()
    paths = {k: root / v for k, v in config['sources'].items() if not k.endswith('_glob')}
    missing = [str(p) for p in paths.values() if not p.exists()]
    if missing:
        raise FileNotFoundError('CitySignal data files not found: ' + ', '.join(missing)
                                + '. Set CIVICPULSE_DATA_DIR to the CitySignal_Data folder.')
    key = (city_id, str(root), _signature(paths.values()))
    if key in _CACHE:
        return _CACHE[key]
    city = CityData(city_id, config, root, sources={k: f'{root.name}/{config["sources"][k]}' for k in paths})
    flow = defaultdict(dict)
    for r in _read(paths['monthly_flow']):
        service, area = r['complaint_type'].upper(), (r['borough_analysis'] or UNSPECIFIED).upper()
        flow[(service, area)][r['year_month']] = {'opened': _int(r['opened_requests']) or 0,
                                                  'closed': _int(r['closed_requests']) or 0,
                                                  'open_end': _int(r['open_backlog_month_end']) or 0}
        city.agency_of[service] = r['agency']
    city.flow = dict(flow)
    svc = defaultdict(dict)
    for r in _read(paths['monthly_service']):
        svc[(r['complaint_type'].upper(), (r['borough_analysis'] or UNSPECIFIED).upper())][r['year_month']] = {
            'requests': _int(r['service_requests']) or 0, 'avg_hours': _float(r['avg_resolution_hours']),
            'valid_n': _int(r['valid_resolution_time_requests']) or 0, 'closure_rate': _float(r['closure_rate_pct'])}
    city.service = dict(svc)
    sat = defaultdict(dict)
    if 'monthly_satisfaction' in paths:
        for r in _read(paths['monthly_satisfaction']):
            sat[(r['complaint_type'].upper(), (r['borough_analysis'] or UNSPECIFIED).upper())][r['year_month']] = {
                'responses': _int(r['survey_responses']) or 0, 'satisfied': _int(r['satisfied_responses']) or 0}
    city.satisfaction = dict(sat)
    totals = defaultdict(int)
    for series in city.flow.values():
        for m, v in series.items():
            totals[m] += v['opened']
    city.months = sorted(totals)
    complete = list(city.months)
    while len(complete) > 3:   # only trailing months can be incomplete (the extraction stops part-way through)
        last = complete[-1]
        usual = median(totals[m] for m in complete[-4:-1])
        if totals[last] < PARTIAL_MONTH_SHARE * usual:
            city.partial_months.insert(0, last)
            complete.pop()
        else:
            break
    city.complete_months = complete
    _CACHE.clear()
    _CACHE[key] = city
    return city


# ---------------------------------------------------------------------- CitySignal outputs (read-only)
def _newest(folder, filename, require=None):
    folder = Path(folder)
    candidates = sorted(folder.glob(f'*/{filename}')) if folder.exists() else []
    for path in reversed(candidates):
        if require is None:
            return path
        try:
            with path.open(encoding='utf-8') as stream:
                if require(json.load(stream)):
                    return path
        except (OSError, ValueError):
            continue
    return None


def latest_phase5():
    path = _newest(PROJECT_ROOT / 'decision_agent/decision_outputs', 'decisions.json',
                   lambda r: r.get('status') == 'completed')
    if not path:
        return None, None
    with path.open(encoding='utf-8') as stream:
        return path, json.load(stream)


def latest_phase4():
    path = _newest(PROJECT_ROOT / 'problem_detection/problem_detection_outputs', 'problems.json')
    if not path:
        return None, None
    with path.open(encoding='utf-8') as stream:
        return path, json.load(stream)


def latest_stage3_scans():
    """Newest Stage 3 trend/anomaly run that has both scans."""
    base = PROJECT_ROOT / 'ml/ml_outputs/trends_anomalies'
    runs = sorted(p for p in base.glob('*') if (p / 'trend_scan.csv').exists() and (p / 'anomaly_scan.csv').exists()) \
        if base.exists() else []
    if not runs:
        return None, [], []
    run = runs[-1]
    return run, _read(run / 'trend_scan.csv'), _read(run / 'anomaly_scan.csv')


def tracker_path():
    configured = os.environ.get('CITYSIGNAL_ACTION_DB')
    if configured:
        return Path(configured)
    from database.importer import default_db_path
    return default_db_path()


def tracker_rows(sql, params=()):
    """Query the action tracker read-only. Returns [] when no tracker exists yet."""
    path = tracker_path()
    if not path.exists():
        return []
    con = sqlite3.connect(f'file:{path.resolve().as_posix()}?mode=ro', uri=True)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, params).fetchall()]
    except sqlite3.OperationalError:
        return []
    finally:
        con.close()


def parse_group(group_id):
    """'complaint_type=DAMAGED TREE | borough_analysis=QUEENS' -> ('DAMAGED TREE', 'QUEENS')."""
    parts = dict(p.strip().split('=', 1) for p in str(group_id).split('|') if '=' in p)
    service = parts.get('complaint_type')
    area = parts.get('borough_analysis') or parts.get('borough')
    return (service.upper() if service else None), (area.upper() if area else None)
