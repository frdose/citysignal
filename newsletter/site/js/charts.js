// Small, dependency-free charts. Colors follow the entity (each service keeps its slot), never its rank.
// Every chart has hover tooltips (data-tip, handled in app.js) and a "Show the numbers" table.
export const SLOTS = { 1: '#2a78d6', 2: '#eb6834', 3: '#1baf7a', 4: '#eda100', 5: '#e87ba4', 6: '#008300', 7: '#6250d6', 8: '#e34948' };
const SEQ = ['#cde2fb', '#b7d3f6', '#9ec5f4', '#86b6ef', '#6da7ec', '#5598e7', '#3987e5', '#2a78d6', '#256abf', '#1c5cab', '#184f95', '#104281'];
export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const num = (n, d = 0) => (n === null || n === undefined || Number.isNaN(n) ? '–' : Number(n).toLocaleString('en-US', { maximumFractionDigits: d, minimumFractionDigits: d }));
export const signed = (n, d = 1, unit = '%') => (n === null || n === undefined ? '–' : `${n > 0 ? '+' : n < 0 ? '−' : '±'}${num(Math.abs(n), d)}${unit}`);
export const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export const monthShort = (ym) => `${MONTHS[+ym.slice(5, 7) - 1]} ${ym.slice(2, 4)}`;
export const monthLong = (ym) => new Date(Date.UTC(+ym.slice(0, 4), +ym.slice(5, 7) - 1, 1)).toLocaleDateString('en-US', { timeZone: 'UTC', month: 'long', year: 'numeric' });

export function table(caption, headers, rows) {
  return `<details class="numbers"><summary>Show the numbers</summary><div class="tscroll"><table><caption>${esc(caption)}</caption><thead><tr>${headers.map((h) => `<th scope="col">${esc(h)}</th>`).join('')}</tr></thead>
    <tbody>${rows.map((r) => `<tr>${r.map((c, i) => (i ? `<td>${esc(c)}</td>` : `<th scope="row">${esc(c)}</th>`)).join('')}</tr>`).join('')}</tbody></table></div></details>`;
}

// Horizontal bars, one row per item.
export function hbars(items, { unit = '', digits = 0, max = null, caption = '', valueLabel = 'Value', extra = null } = {}) {
  const top = max ?? Math.max(...items.map((i) => Math.abs(i.value || 0)), 1);
  const rows = items.map((i) => {
    const w = Math.max(1.5, (Math.abs(i.value || 0) / top) * 100);
    const color = i.color || SLOTS[i.slot] || 'var(--accent-2)';
    const tip = `${i.label}: ${num(i.value, digits)}${unit}${i.note ? ` · ${i.note}` : ''}`;
    return `<div class="hbar" data-tip="${esc(tip)}"><span class="hbar-label">${esc(i.label)}${i.note ? `<small>${esc(i.note)}</small>` : ''}</span>
      <span class="hbar-track"><span class="hbar-fill" style="width:${w}%;background:${color}"></span></span>
      <span class="hbar-value">${num(i.value, digits)}${esc(unit)}</span></div>`;
  }).join('');
  const t = table(caption, ['Item', valueLabel + (unit ? ` (${unit.trim()})` : ''), ...(extra ? [extra.header] : [])],
    items.map((i) => [i.label, num(i.value, digits), ...(extra ? [extra.value(i)] : [])]));
  return `<div class="hbars" role="img" aria-label="${esc(caption)}">${rows}</div>${t}`;
}

// 100% segmented bar with legend (category distribution).
export function segmented(items, { caption = '' } = {}) {
  const total = items.reduce((s, i) => s + i.value, 0) || 1;
  const segs = items.map((i) => `<span class="seg" style="flex:${i.value};background:${SLOTS[i.slot]}" data-tip="${esc(`${i.label}: ${num(i.value)} (${num(i.value / total * 100, 1)}%)`)}"></span>`).join('');
  const legend = items.map((i) => `<li><i style="background:${SLOTS[i.slot]}"></i>${esc(i.label)} <b>${num(i.value / total * 100, 1)}%</b></li>`).join('');
  return `<div class="segbar" role="img" aria-label="${esc(caption)}">${segs}</div><ul class="legend">${legend}</ul>
    ${table(caption, ['Service', 'Requests', 'Share'], items.map((i) => [i.label, num(i.value), `${num(i.value / total * 100, 1)}%`]))}`;
}

// Line chart over months. series: [{name, slot|color, values: {ym: v}}]
export function lineChart(series, months, { height = 220, yFmt = (v) => num(v), caption = '', unit = '', yMin = null } = {}) {
  const W = 640, H = height, L = 52, R = 16, Tp = 14, Bt = 28;
  const all = series.flatMap((s) => months.map((m) => s.values[m]).filter((v) => v !== undefined && v !== null));
  let lo = yMin ?? Math.min(...all), hi = Math.max(...all);
  if (yMin === null) lo = Math.max(0, lo - (hi - lo) * 0.15);
  const pad = (hi - lo) * 0.08 || 1; hi += pad;
  const x = (i) => L + (i * (W - L - R)) / Math.max(1, months.length - 1);
  const y = (v) => Tp + (1 - (v - lo) / (hi - lo)) * (H - Tp - Bt);
  const ticks = [0, 0.5, 1].map((f) => lo + f * (hi - lo));
  const grid = ticks.map((t) => `<line x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}" class="grid"/><text x="${L - 8}" y="${y(t) + 4}" class="axis" text-anchor="end">${esc(yFmt(t))}</text>`).join('');
  const step = Math.ceil(months.length / 8);
  const xl = months.map((m, i) => (i % step === 0 || i === months.length - 1 ? `<text x="${x(i)}" y="${H - 8}" class="axis" text-anchor="middle">${monthShort(m)}</text>` : '')).join('');
  const lines = series.map((s) => {
    const color = s.color || SLOTS[s.slot];
    const pts = months.map((m, i) => (s.values[m] === undefined || s.values[m] === null ? null : `${x(i)},${y(s.values[m])}`)).filter(Boolean);
    const last = months.length - 1;
    return `<polyline points="${pts.join(' ')}" fill="none" stroke="${color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
      ${s.values[months[last]] !== undefined ? `<circle cx="${x(last)}" cy="${y(s.values[months[last]])}" r="4" fill="${color}" stroke="var(--paper)" stroke-width="2"/>` : ''}`;
  }).join('');
  const hover = months.map((m, i) => {
    const tip = `${monthLong(m)} · ` + series.map((s) => `${s.name}: ${s.values[m] === undefined ? '–' : yFmt(s.values[m])}${unit}`).join(' · ');
    const w = (W - L - R) / Math.max(1, months.length - 1);
    return `<rect class="hit" x="${x(i) - w / 2}" y="${Tp}" width="${w}" height="${H - Tp - Bt}" data-tip="${esc(tip)}" data-x="${x(i)}"/>`;
  }).join('');
  const legend = series.length > 1 ? `<ul class="legend">${series.map((s) => `<li><i style="background:${s.color || SLOTS[s.slot]}"></i>${esc(s.name)}</li>`).join('')}</ul>` : '';
  const t = table(caption, ['Month', ...series.map((s) => s.name)], months.map((m) => [monthLong(m), ...series.map((s) => (s.values[m] === undefined ? '–' : yFmt(s.values[m]) + unit))]));
  return `<figure class="chart"><svg viewBox="0 0 ${W} ${H}" class="linechart" role="img" aria-label="${esc(caption)}">${grid}${xl}${lines}<line class="crosshair" x1="0" x2="0" y1="${Tp}" y2="${H - Bt}"/>${hover}</svg>${legend}${t}</figure>`;
}

// Daily columns for the request-level window; missing days are labelled, never drawn as zero.
export function dailyColumns(daily, { caption = '' } = {}) {
  const W = 640, H = 180, L = 40, Bt = 30, Tp = 12;
  const max = Math.max(...daily.map((d) => d.requests || 0), 1);
  const bw = (W - L - 10) / daily.length;
  const cols = daily.map((d, i) => {
    const x = L + i * bw + 2;
    const label = d.day.slice(5).replace('-', '/');
    const xl = (i % 2 === 0) ? `<text x="${x + bw / 2 - 2}" y="${H - 10}" class="axis" text-anchor="middle">${label}</text>` : '';
    if (d.coverage === 'missing') return `<rect x="${x}" y="${Tp}" width="${bw - 4}" height="${H - Tp - Bt}" class="nodata" data-tip="${esc(`${d.day}: no data in the extracts (not zero requests)`)}"/>${xl}`;
    const h = (d.requests / max) * (H - Tp - Bt);
    const cls = d.coverage === 'partial' ? 'col partial' : 'col';
    return `<rect x="${x}" y="${H - Bt - h}" width="${bw - 4}" height="${h}" rx="3" class="${cls}" data-tip="${esc(`${d.day}: ${num(d.requests)} requests${d.coverage === 'partial' ? ' (partial day)' : ''}`)}"/>${xl}`;
  }).join('');
  return `<figure class="chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(caption)}"><defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" stroke="var(--rule)" stroke-width="3"/></pattern></defs>
    <line x1="${L}" x2="${W - 10}" y1="${H - Bt}" y2="${H - Bt}" class="grid"/><text x="${L - 6}" y="${Tp + 8}" class="axis" text-anchor="end">${num(max)}</text>${cols}</svg>
    <ul class="legend"><li><i style="background:var(--accent-2)"></i>Full day</li><li><i class="partial-key"></i>Partial day</li><li><i class="nodata-key"></i>No data</li></ul>
    ${table(caption, ['Day', 'Requests', 'Coverage'], daily.map((d) => [d.day, d.requests === null ? 'no data' : num(d.requests), d.coverage]))}</figure>`;
}

// Borough x service heat matrix (sequential blue: darker = more requests).
export function matrix(rows, services, labels, { caption = '' } = {}) {
  const max = Math.max(...rows.flatMap((r) => services.map((s) => r.values[s] || 0)), 1);
  const color = (v) => SEQ[Math.min(SEQ.length - 1, Math.floor(Math.sqrt(v / max) * (SEQ.length - 1)))];
  const ink = (v) => (Math.sqrt(v / max) > 0.6 ? '#fff' : '#1d1b18');
  const head = `<div class="mx-row mx-head"><span></span>${services.map((s) => `<span>${esc(labels[s])}</span>`).join('')}</div>`;
  const body = rows.map((r) => `<div class="mx-row"><span class="mx-label">${esc(r.label)}</span>${services.map((s) => {
    const v = r.values[s] || 0;
    return `<span class="mx-cell" style="background:${color(v)};color:${ink(v)}" data-tip="${esc(`${r.label} · ${labels[s]}: ${num(v)} requests`)}">${num(v)}</span>`;
  }).join('')}</div>`).join('');
  return `<div class="matrix" role="img" aria-label="${esc(caption)}">${head}${body}</div>
    ${table(caption, ['Borough', ...services.map((s) => labels[s])], rows.map((r) => [r.label, ...services.map((s) => num(r.values[s] || 0))]))}`;
}

export function sparkline(values, { w = 120, h = 32, color = 'var(--accent-2)' } = {}) {
  const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
  const pts = values.map((v, i) => `${(i * w) / (values.length - 1)},${h - 3 - ((v - lo) / span) * (h - 6)}`).join(' ');
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" aria-hidden="true"><polyline points="${pts}" fill="none" stroke="${color}" stroke-width="2" stroke-linecap="round"/></svg>`;
}
