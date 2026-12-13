"""Small SVG charts in the CitySignal theme (no chart library needed).

Colours come from the theme's CSS variables, so the same chart works in light and dark mode.
Every chart has an accessible description and hover titles with the exact values.
"""
from __future__ import annotations

from html import escape

# Mid-tone categorical colours that read on both the light and the dark background (never the risk colours).
SERIES_COLORS = ('var(--navyBar)', '#E0A400', '#C2549D', '#2BA3A3', '#8A8F99')
W, H = 1100, 300
PAD_L, PAD_R, PAD_T, PAD_B = 70, 20, 16, 36


def _fmt(v):
    if v is None:
        return '—'
    return f'{v:,.0f}' if abs(v) >= 100 or float(v).is_integer() else f'{v:,.1f}'


def _nice_max(v):
    if v <= 0:
        return 1
    mag = 10 ** (len(str(int(v))) - 1)
    for step in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if step * mag >= v:
            return step * mag
    return 10 * mag


def _axis(top, height=H):
    lines = []
    for i in range(5):
        value = top * i / 4
        y = height - PAD_B - (height - PAD_T - PAD_B) * i / 4
        lines.append(f'<line x1="{PAD_L}" x2="{W - PAD_R}" y1="{y:.1f}" y2="{y:.1f}" stroke="var(--border)" '
                     f'stroke-width="1"/><text x="{PAD_L - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="12" '
                     f'fill="var(--muted)">{_fmt(value)}</text>')
    return ''.join(lines)


def _color(series, i):
    return series.get('color') or SERIES_COLORS[i % len(SERIES_COLORS)]


def _legend(series, extra=''):
    items = ''.join(f'<span class="cs-leg"><span class="cs-sq" style="background:{_color(s, i)}'
                    f'{";opacity:.5" if s.get("dashed") else ""}"></span>{escape(s["name"])}</span>'
                    for i, s in enumerate(series))
    return f'<div class="cs-legend">{items}{extra}</div>'


def line_chart(labels, series, band=None, divider=None, title=''):
    """series: [{'name', 'values', 'dashed'?}]; band: {'low': [...], 'high': [...], 'name'} on the same x positions;
    divider: index where simulated months start (draws a vertical line)."""
    values = [v for s in series for v in s['values'] if v is not None]
    if band:
        values += [v for v in band['high'] if v is not None]
    if not values or not labels:
        return ''
    top = _nice_max(max(values))
    n = len(labels)
    step = (W - PAD_L - PAD_R) / max(n - 1, 1)
    x = lambda i: PAD_L + i * step
    y = lambda v: H - PAD_B - (H - PAD_T - PAD_B) * (v / top)
    parts = [_axis(top)]
    if band:
        idx = [i for i in range(n) if band['low'][i] is not None and band['high'][i] is not None]
        if idx:
            upper = ' '.join(f'{x(i):.1f},{y(band["high"][i]):.1f}' for i in idx)
            lower = ' '.join(f'{x(i):.1f},{y(band["low"][i]):.1f}' for i in reversed(idx))
            parts.append(f'<polygon points="{upper} {lower}" fill="var(--accent)" opacity="0.18"><title>'
                         f'{escape(band.get("name", "Uncertainty band"))}</title></polygon>')
    if divider is not None and 0 < divider < n:
        dx = (x(divider - 1) + x(divider)) / 2
        parts.append(f'<line x1="{dx:.1f}" x2="{dx:.1f}" y1="{PAD_T}" y2="{H - PAD_B}" stroke="var(--muted)" '
                     f'stroke-dasharray="4 4"/><text x="{dx + 6:.1f}" y="{PAD_T + 12}" font-size="12" '
                     f'fill="var(--muted)">Simulated →</text><text x="{dx - 6:.1f}" y="{PAD_T + 12}" font-size="12" '
                     f'text-anchor="end" fill="var(--muted)">← Actual</text>')
    for si, s in enumerate(series):
        color = _color(s, si)
        pts = [(i, v) for i, v in enumerate(s['values']) if v is not None]
        if not pts:
            continue
        path = ' '.join(f'{"M" if k == 0 else "L"}{x(i):.1f},{y(v):.1f}' for k, (i, v) in enumerate(pts))
        dash = ' stroke-dasharray="6 5"' if s.get('dashed') else ''
        parts.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2.5"{dash}/>')
        for i, v in pts:
            parts.append(f'<circle cx="{x(i):.1f}" cy="{y(v):.1f}" r="3.5" fill="{color}"><title>{escape(s["name"])}, '
                         f'{escape(labels[i])}: {_fmt(v)}</title></circle>')
    every = max(1, -(-n // 9))
    for i, label in enumerate(labels):
        if (i % every == 0 and n - 1 - i >= max(1, every * 0.6)) or i == n - 1:
            anchor = 'end' if i == n - 1 and n > 1 else 'start' if i == 0 and n > 1 else 'middle'
            parts.append(f'<text x="{x(i):.1f}" y="{H - 10}" text-anchor="{anchor}" font-size="12" '
                         f'fill="var(--muted)">{escape(label)}</text>')
    desc = escape(title or '; '.join(f'{s["name"]}: ' + ', '.join(f'{l} {_fmt(v)}' for l, v in zip(labels, s['values']))
                                     for s in series)[:900])
    band_legend = (f'<span class="cs-leg"><span class="cs-sq" style="background:var(--accent);opacity:.35"></span>'
                   f'{escape(band.get("name", "Uncertainty band"))}</span>') if band else ''
    return (f'<div class="cs-svg"><svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="{desc}" '
            f'preserveAspectRatio="xMidYMid meet">{"".join(parts)}</svg>{_legend(series, band_legend)}</div>')


def bar_chart(labels, series, title=''):
    """Grouped vertical bars."""
    values = [v for s in series for v in s['values'] if v is not None]
    if not values or not labels:
        return ''
    top = _nice_max(max(values))
    n, k = len(labels), len(series)
    group = (W - PAD_L - PAD_R) / n
    bar = min(46, group * 0.7 / k)
    parts = [_axis(top)]
    for i, label in enumerate(labels):
        gx = PAD_L + group * i + (group - bar * k) / 2
        for si, s in enumerate(series):
            v = s['values'][i]
            if v is None:
                continue
            h = (H - PAD_T - PAD_B) * (v / top)
            parts.append(f'<rect x="{gx + si * bar:.1f}" y="{H - PAD_B - h:.1f}" width="{bar - 3:.1f}" height="{h:.1f}" '
                         f'rx="3" fill="{_color(s, si)}"><title>{escape(s["name"])}, '
                         f'{escape(label)}: {_fmt(v)}</title></rect>')
        parts.append(f'<text x="{PAD_L + group * (i + 0.5):.1f}" y="{H - 10}" text-anchor="middle" font-size="12" '
                     f'fill="var(--muted)">{escape(label)}</text>')
    desc = escape(title or '; '.join(f'{l}: ' + ', '.join(f'{s["name"]} {_fmt(s["values"][i])}' for s in series)
                                     for i, l in enumerate(labels))[:900])
    return (f'<div class="cs-svg"><svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="{desc}">'
            f'{"".join(parts)}</svg>{_legend(series)}</div>')


def hbar_chart(labels, values, name='', highlight=None):
    """Horizontal bars, one per label (rankings)."""
    if not labels:
        return ''
    top = max(values) or 1
    row = 30
    label_w = 300
    height = row * len(labels) + 10
    parts = []
    for i, (label, v) in enumerate(zip(labels, values)):
        y = 6 + i * row
        width = (W - label_w - 110) * v / top
        color = 'var(--accent)' if highlight is not None and i == highlight else 'var(--navyBar)'
        parts.append(f'<text x="{label_w - 10}" y="{y + 18}" text-anchor="end" font-size="13" fill="var(--text)">'
                     f'{escape(label[:40])}</text><rect x="{label_w}" y="{y + 4}" width="{max(width, 1):.1f}" height="18" '
                     f'rx="3" fill="{color}"><title>{escape(label)}: {_fmt(v)}</title></rect>'
                     f'<text x="{label_w + width + 8:.1f}" y="{y + 18}" font-size="13" fill="var(--text)">{_fmt(v)}</text>')
    desc = escape((name + ': ' if name else '') + '; '.join(f'{l} {_fmt(v)}' for l, v in zip(labels, values))[:900])
    return (f'<div class="cs-svg"><svg viewBox="0 0 {W} {height}" width="100%" role="img" aria-label="{desc}">'
            f'{"".join(parts)}</svg></div>')


def daily_chart(days, name='Requests'):
    """Daily counts for the request-level window. Missing days show a 'no data' marker, never a zero bar;
    partial days are drawn lighter with a dashed outline (data rule 6)."""
    if not days:
        return ''
    values = [d['requests'] for d in days if d['requests'] is not None]
    top = _nice_max(max(values) if values else 1)
    n = len(days)
    group = (W - PAD_L - PAD_R) / n
    bar = min(46, group * 0.7)
    parts = [_axis(top)]
    for i, d in enumerate(days):
        x = PAD_L + group * i + (group - bar) / 2
        label = d['day'][5:]
        if d['coverage'] == 'missing' or d['requests'] is None:
            parts.append(f'<rect x="{x:.1f}" y="{PAD_T:.1f}" width="{bar:.1f}" height="{H - PAD_T - PAD_B:.1f}" '
                         f'fill="url(#cs-hatch)" opacity="0.6"><title>{escape(d["day"])}: no records in the extracts '
                         f'(coverage gap, not zero demand)</title></rect>'
                         f'<text x="{x + bar / 2:.1f}" y="{H - PAD_B - 8:.1f}" text-anchor="middle" font-size="11" '
                         f'fill="var(--muted)">no data</text>')
        else:
            h = (H - PAD_T - PAD_B) * (d['requests'] / top)
            partial = d['coverage'] == 'partial'
            style = ('fill="var(--navyBar)" opacity="0.35" stroke="var(--navyBar)" stroke-dasharray="4 3"' if partial
                     else 'fill="var(--navyBar)"')
            parts.append(f'<rect x="{x:.1f}" y="{H - PAD_B - h:.1f}" width="{bar:.1f}" height="{max(h, 1):.1f}" rx="2" '
                         f'{style}><title>{escape(d["day"])}: {_fmt(d["requests"])} {escape(name.lower())}'
                         f'{" (partial day: extract incomplete)" if partial else ""}</title></rect>')
        if i % max(1, -(-n // 12)) == 0 or i == n - 1:
            parts.append(f'<text x="{x + bar / 2:.1f}" y="{H - 10}" text-anchor="middle" font-size="12" '
                         f'fill="var(--muted)">{escape(label)}</text>')
    defs = ('<defs><pattern id="cs-hatch" width="8" height="8" patternUnits="userSpaceOnUse" '
            'patternTransform="rotate(45)"><rect width="8" height="8" fill="var(--surface2)"/>'
            '<line x1="0" y1="0" x2="0" y2="8" stroke="var(--border)" stroke-width="3"/></pattern></defs>')
    missing = [d['day'] for d in days if d['coverage'] == 'missing']
    partial = [d['day'] for d in days if d['coverage'] == 'partial']
    desc = escape(f'{name} per day. Missing days: {", ".join(missing) or "none"}. Partial days: '
                  f'{", ".join(partial) or "none"}.')
    legend = (f'<div class="cs-legend"><span class="cs-leg"><span class="cs-sq" style="background:var(--navyBar)">'
              f'</span>Full day</span><span class="cs-leg"><span class="cs-sq" style="background:var(--navyBar);'
              f'opacity:.35"></span>Partial day (extract incomplete)</span><span class="cs-leg"><span class="cs-sq" '
              f'style="background:var(--surface2);border:1px solid var(--border)"></span>No data (coverage gap, not zero)'
              f'</span></div>')
    return (f'<div class="cs-svg"><svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="{desc}">{defs}'
            f'{"".join(parts)}</svg>{legend}</div>')


def from_spec(spec):
    """Render the chart dictionaries produced by the Early Warning System and the analyst."""
    if not spec:
        return ''
    if spec['kind'] == 'line':
        return line_chart(spec['labels'], spec['series'])
    if spec['kind'] == 'bars':
        return bar_chart(spec['labels'], spec['series'])
    if spec['kind'] == 'daily':
        return daily_chart(spec['days'], spec.get('name', 'Requests'))
    if spec['kind'] == 'hbars':
        return hbar_chart(spec['labels'], spec['series'][0]['values'], spec['series'][0]['name'])
    return ''


CSS = """
.cs-svg { margin: 6px 0 10px; }
.cs-svg svg { display: block; max-width: 100%; height: auto; font-family: 'IBM Plex Sans', system-ui, sans-serif; }
.cs-legend { display: flex; flex-wrap: wrap; gap: 14px; font-size: 14px; color: var(--muted); margin-top: 4px; }
.cs-leg { display: inline-flex; align-items: center; gap: 6px; }
.cs-leg .cs-sq { width: 12px; height: 12px; border-radius: 3px; display: inline-block; }
"""
