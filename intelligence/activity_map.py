"""Recent activity map (not linked in the application since the v4.1 navigation; kept for later use): where the request-level records of the 17-day window are located.

Data: the deduplicated request-level extracts (citydata.recent_requests). Rules applied:
* only requests with valid NYC coordinates are drawn; the others are counted and listed by service and borough,
  and stay in every total (rule 3);
* ZIP circles sit at the average coordinates of that ZIP's requests: an approximate average request location,
  not a ZIP boundary (no boundary file is used or invented);
* agency-marked duplicates stay in the counts and on the density layer, and are left out of the possible-repeat
  layer only (rule 4); repeats are "possible repeat reports" with their matching criteria (rule 5);
* the daily chart shows missing and partial days (rule 6); nothing here is added to monthly totals (rule 1).

The map is drawn as SVG in an equirectangular projection corrected for latitude (x scaled by cos 40.7 deg).
There is no base map: positions are relative, and the five borough names mark the average location of each
borough's requests.
"""
from __future__ import annotations

import math
from collections import defaultdict
from html import escape

from intelligence import citydata as cd
from intelligence import early_warning as ew

W, H = 900, 820
PAD = 20
CELL = 0.005               # density grid: 0.005 deg (~550 m north-south, ~420 m east-west)
MAX_POINTS = 6000          # individual points are drawn only below this count
LAYERS = {'density': 'Density grid', 'points': 'Individual requests', 'zip': 'ZIP codes (approximate average location)',
          'repeat': 'Possible repeat reports'}
ZIP_NOTE = ('Each circle is placed at the average coordinates of the ZIP code\'s requests in the window: an approximate '
            'average request location, not a ZIP boundary. Circle area is proportional to the number of requests.')
COLORS = {'DAMAGED TREE': '#2BA3A3', 'HEAT/HOT WATER': '#C2549D', 'ILLEGAL PARKING': '#E0A400',
          'MISSED COLLECTION': '#8A8F99', 'STREET CONDITION': '#4F7CC9'}


def _projector():
    lat0, lat1 = cd.NYC_BOUNDS['lat']
    lon0, lon1 = cd.NYC_BOUNDS['lon']
    k = math.cos(math.radians((lat0 + lat1) / 2))
    span_x, span_y = (lon1 - lon0) * k, lat1 - lat0
    scale = min((W - 2 * PAD) / span_x, (H - 2 * PAD) / span_y)

    def project(lat, lon):
        return PAD + (lon - lon0) * k * scale, H - PAD - (lat - lat0) * scale
    return project, scale * k


def select(city, services=None, areas=None, start=None, end=None):
    """Requests in the filters (all of them, with and without coordinates)."""
    rows = []
    for r in city.recent_requests():
        day = r['created'][:10]
        if services and r['service'] not in services:
            continue
        if areas and r['area'] not in areas:
            continue
        if (start and day < start) or (end and day > end):
            continue
        rows.append(r)
    return rows


def summary(rows):
    mapped = [r for r in rows if r['lat'] is not None]
    missing = defaultdict(int)
    for r in rows:
        if r['lat'] is None:
            missing[(cd.service_label(r['service']), cd.area_label(r['area']))] += 1
    return {'requests': len(rows), 'mapped': len(mapped), 'not_mapped': len(rows) - len(mapped),
            'no_coordinates': sum(1 for r in rows if not r['has_coordinates']),
            'invalid_or_outside': sum(1 for r in rows if r['has_coordinates'] and r['lat'] is None),
            'not_mapped_by_scope': sorted(missing.items(), key=lambda x: -x[1]),
            'agency_duplicates': sum(1 for r in rows if r['agency_duplicate'])}


def density(rows):
    cells = defaultdict(int)
    for r in rows:
        if r['lat'] is not None:
            cells[(math.floor(r['lat'] / CELL), math.floor(r['lon'] / CELL))] += 1
    return cells


def zip_points(rows):
    groups = defaultdict(list)
    for r in rows:
        if r['lat'] is not None and r['zip']:
            groups[r['zip']].append(r)
    out = []
    for z, items in groups.items():
        out.append({'zip': z, 'requests': len(items), 'lat': sum(r['lat'] for r in items) / len(items),
                    'lon': sum(r['lon'] for r in items) / len(items),
                    'area': max({r['area'] for r in items}, key=lambda a: sum(1 for r in items if r['area'] == a))})
    return sorted(out, key=lambda x: -x['requests'])


def repeat_points(city, rows, minimum=ew.REPEAT_MIN):
    """Locations with possible repeat reports among the filtered requests (agency duplicates excluded)."""
    ids = {r['id'] for r in rows}
    out = defaultdict(lambda: {'requests': 0, 'days': set()})
    for key, items in city.possible_repeat_groups(minimum=2).items():
        items = [r for r in items if r['id'] in ids]
        if len(items) < 2:
            continue
        service, _, lat, lon, day = key
        spot = out[(service, lat, lon)]
        spot['requests'] += len(items)
        spot['days'].add(day)
        spot['area'] = items[0]['area']
    points = [{'service': s, 'lat': lat, 'lon': lon, 'requests': v['requests'], 'days': len(v['days']),
               'area': v['area']} for (s, lat, lon), v in out.items() if v['requests'] >= minimum]
    return sorted(points, key=lambda x: -x['requests'])


def _area_labels(rows, project):
    sums = defaultdict(lambda: [0.0, 0.0, 0])
    for r in rows:
        if r['lat'] is not None and r['area'] != cd.UNSPECIFIED:
            s = sums[r['area']]
            s[0] += r['lat']
            s[1] += r['lon']
            s[2] += 1
    out = []
    for area, (lat, lon, n) in sums.items():
        x, y = project(lat / n, lon / n)
        out.append(f'<text x="{x:.0f}" y="{y:.0f}" text-anchor="middle" font-size="15" font-weight="700" '
                   f'fill="var(--heading)" stroke="var(--surface)" stroke-width="4" paint-order="stroke" '
                   f'opacity="0.9">{escape(cd.area_label(area))}</text>')
    return ''.join(out)


def svg(city, rows, layer='density'):
    """The map as SVG markup for the chosen layer."""
    project, px_per_deg = _projector()
    parts = []
    mapped = [r for r in rows if r['lat'] is not None]
    note = ''
    if layer == 'points' and len(mapped) > MAX_POINTS:
        layer, note = 'density', (f'{len(mapped):,} requests are too many to draw one by one; showing the density grid. '
                                  f'Narrow the filters to under {MAX_POINTS:,} to see individual requests.')
    if layer == 'density':
        cells = density(rows)
        top = max(cells.values()) if cells else 1
        size = CELL * px_per_deg
        for (i, j), n in cells.items():
            x, y = project((i + 1) * CELL, j * CELL)
            opacity = 0.15 + 0.85 * math.sqrt(n / top)
            parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{size:.1f}" height="{CELL * _lat_px():.1f}" '
                         f'fill="var(--navyBar)" opacity="{opacity:.2f}"><title>{n:,} requests in this cell</title></rect>')
        legend = (f'Each square is about 550 m × 420 m; darker = more requests (highest cell: {top:,}).')
    elif layer == 'points':
        for r in mapped:
            x, y = project(r['lat'], r['lon'])
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.2" fill="{COLORS.get(r["service"], "#8A8F99")}" '
                         f'opacity="0.75"><title>{escape(cd.service_label(r["service"]))} · {escape(r["created"][:16])}'
                         f'{" · agency-marked duplicate" if r["agency_duplicate"] else ""}</title></circle>')
        legend = ' · '.join(f'<span style="color:{c}">●</span> {escape(cd.service_label(s))}' for s, c in COLORS.items())
    elif layer == 'zip':
        zips = zip_points(rows)
        top = zips[0]['requests'] if zips else 1
        for z in reversed(zips):
            x, y = project(z['lat'], z['lon'])
            radius = 3 + 22 * math.sqrt(z['requests'] / top)
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="#E0A400" fill-opacity="0.45" '
                         f'stroke="var(--navyBar)" stroke-width="1"><title>ZIP {escape(z["zip"])}: {z["requests"]:,} '
                         f'requests (circle at the average request location, not the ZIP boundary)</title></circle>')
        legend = escape(ZIP_NOTE)
    else:
        spots = repeat_points(city, rows)
        top = spots[0]['requests'] if spots else 1
        for s in reversed(spots):
            x, y = project(s['lat'], s['lon'])
            radius = 4 + 16 * math.sqrt(s['requests'] / top)
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="#C2549D" fill-opacity="0.55" '
                         f'stroke="var(--heading)" stroke-width="1"><title>{escape(cd.service_label(s["service"]))}: '
                         f'{s["requests"]} possible repeat reports at ({s["lat"]:.4f}, {s["lon"]:.4f}) on {s["days"]} '
                         f'day(s)</title></circle>')
        legend = escape(f'Locations with at least {ew.REPEAT_MIN} possible repeat reports. {ew.REPEAT_CRITERIA}')
    labels = _area_labels(rows, project)
    desc = escape(f'Map of {len(mapped):,} requests with valid coordinates, layer: {LAYERS[layer]}.')
    markup = (f'<div class="cs-svg"><svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="{desc}" '
              f'style="max-width:{W}px;background:var(--surface2);border-radius:12px">{"".join(parts)}{labels}</svg>'
              f'<p class="cs-note">{legend}</p>' + (f'<p class="cs-note"><b>{escape(note)}</b></p>' if note else '')
              + '</div>')
    return markup, layer


def _lat_px():
    lat0, lat1 = cd.NYC_BOUNDS['lat']
    lon0, lon1 = cd.NYC_BOUNDS['lon']
    k = math.cos(math.radians((lat0 + lat1) / 2))
    return min((W - 2 * PAD) / ((lon1 - lon0) * k), (H - 2 * PAD) / (lat1 - lat0))
