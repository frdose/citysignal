// Themes: built-in registry, resolution (manual > schedule > occasions > season > classic) and rendering.
import { activeOccasions, activeSchedule, seasonFor, localDate, NY } from './calendar.js';
import { character, garland, PATTERNS } from './art.js';

const base = {
  paper: '#fbf7ef', paper2: '#f3ecdf', ink: '#1d1b18', ink2: '#4a4640', muted: '#77716a', rule: '#d9d0c1',
  accent: '#b3261e', accent2: '#1f4e79', accentSoft: '#f1e3d3',
  heroSky: '#f3e6cf', heroFar: '#e2d3b8', heroMid: '#c9b79a', heroNear: '#6d5e4b', heroWater: '#dccbb0',
};
const T = (name, group, colors, extra = {}) => ({ name, group, colors: { ...base, ...colors }, particles: [], character: null, garland: null, pattern: 'none', hero: 'day', ...extra });

export const THEMES = {
  classic: T('Classic Edition', 'Classic', {}, { pattern: 'dots' }),
  // Seasons
  winter: T('Winter', 'Seasons', { paper: '#f6f8fa', paper2: '#e8eef4', accent: '#2f6690', accent2: '#3a7ca5', accentSoft: '#dde9f3', heroSky: '#dfe9f2', heroFar: '#c7d6e4', heroMid: '#a9bfd3', heroNear: '#3d5a73', heroWater: '#c3d4e3' }, { particles: ['snow'], character: 'snowman', hero: 'day' }),
  spring: T('Spring', 'Seasons', { paper: '#fdf8f6', paper2: '#f7ecef', accent: '#c2577a', accent2: '#5a8f5a', accentSoft: '#f7e1e8', heroSky: '#fbe8ee', heroFar: '#f2d2dc', heroMid: '#dcb6c4', heroNear: '#6b5a62', heroWater: '#d9e8dd' }, { particles: ['petal', 'butterfly'], character: 'flower', garland: 'hearts' }),
  summer: T('Summer', 'Seasons', { paper: '#fffaf0', paper2: '#fff0d6', accent: '#e07a10', accent2: '#1b8fb0', accentSoft: '#ffe7c2', heroSky: '#ffe9b8', heroFar: '#ffd58a', heroMid: '#f6b860', heroNear: '#7a4a1a', heroWater: '#9fd6e6' }, { particles: ['bubble'], character: 'icecream', garland: 'bunting' }),
  autumn: T('Autumn', 'Seasons', { paper: '#fbf5ec', paper2: '#f4e6d2', accent: '#b5541c', accent2: '#7a4a22', accentSoft: '#f3dcc3', heroSky: '#f6dfc0', heroFar: '#ecc79a', heroMid: '#d6a26c', heroNear: '#5e3a1e', heroWater: '#e2c29c' }, { particles: ['leaf'], character: 'pumpkin', garland: 'leaves' }),
  // NYC & holidays
  christmas: T('Christmas Edition', 'Holidays', { paper: '#fbf6ec', paper2: '#f2e8d6', accent: '#b3261e', accent2: '#1f6b3a', accentSoft: '#f3dcd4', heroSky: '#1e3550', heroFar: '#2b4a6b', heroMid: '#3a5f85', heroNear: '#0f1f30', heroWater: '#26415f' }, { particles: ['snow'], character: 'snowman', garland: 'lights', hero: 'night', pattern: 'checks' }),
  newyear: T("New Year's Edition", 'Holidays', { paper: '#fbf8f1', paper2: '#f1ead8', accent: '#b08d3a', accent2: '#1d1b18', accentSoft: '#efe3c2', heroSky: '#141a33', heroFar: '#232c52', heroMid: '#323f70', heroNear: '#0a0d1c', heroWater: '#1c2447' }, { particles: ['confetti', 'sparkle'], character: 'firework', garland: 'stars', hero: 'night' }),
  valentine: T("Valentine's Edition", 'Holidays', { paper: '#fff8f8', paper2: '#fbe9ec', accent: '#c8234b', accent2: '#e86a8c', accentSoft: '#fadbe3', heroSky: '#fde1e8', heroFar: '#f7c5d2', heroMid: '#eea3b8', heroNear: '#6e2a3c', heroWater: '#f6cfda' }, { particles: ['heart'], character: 'heart', garland: 'hearts' }),
  easter: T('Easter Edition', 'Holidays', { paper: '#fdfbf3', paper2: '#f3f1df', accent: '#8e6bbf', accent2: '#4fa37a', accentSoft: '#ece3f6', heroSky: '#eaf3e6', heroFar: '#d9e9d2', heroMid: '#c2dcc0', heroNear: '#4b5f45', heroWater: '#d6ebe2' }, { particles: ['petal'], character: 'bunny', garland: 'bunting' }),
  halloween: T('Halloween Edition', 'Holidays', { paper: '#faf5ee', paper2: '#efe4d6', accent: '#e06a10', accent2: '#5b2a86', accentSoft: '#f6dcc4', heroSky: '#2a1d3a', heroFar: '#3c2a52', heroMid: '#4f386b', heroNear: '#120c1a', heroWater: '#31224a' }, { particles: ['bat', 'leaf'], character: 'ghost', garland: 'bunting', hero: 'night' }),
  thanksgiving: T('Thanksgiving Edition', 'Holidays', { paper: '#fbf5ec', paper2: '#f3e3cc', accent: '#a8471a', accent2: '#c48a1b', accentSoft: '#f2dcc2', heroSky: '#f6dcb8', heroFar: '#e9c18e', heroMid: '#d29c5f', heroNear: '#5a3418', heroWater: '#e3c193' }, { particles: ['leaf'], character: 'turkey', garland: 'leaves' }),
  marathon: T('Marathon Edition', 'NYC', { accent: '#e2401c', accent2: '#1f4e79', accentSoft: '#f8ddd3' }, { particles: ['confetti'], character: 'shoe', garland: 'bunting' }),
  // UAE
  'uae-national': T('UAE National Day - Eid Al Etihad', 'UAE', { paper: '#fbfaf6', paper2: '#eef3ee', accent: '#c8102e', accent2: '#00732f', accentSoft: '#f4dcdc', heroSky: '#e9f1ea', heroFar: '#cfe0d2', heroMid: '#a9c7b0', heroNear: '#14251a', heroWater: '#d2e3d6' }, { particles: ['confetti', 'sparkle'], character: 'uaeflag', garland: 'uae', pattern: 'arabesque', arabic: 'عيد الاتحاد', arabicNote: 'Eid Al Etihad' }),
  'uae-flag': T('UAE Flag Day', 'UAE', { paper: '#fbfaf6', paper2: '#eef3ee', accent: '#00732f', accent2: '#c8102e', accentSoft: '#dcefe2' }, { particles: ['confetti'], character: 'uaeflag', garland: 'uae', pattern: 'arabesque', arabic: 'يوم العلم', arabicNote: 'Flag Day' }),
  'uae-commemoration': T('UAE Commemoration Day', 'UAE', { paper: '#f8f7f4', paper2: '#ecebe6', accent: '#7a1f2b', accent2: '#2d4a37', accentSoft: '#ead9db' }, { particles: [], character: 'palm', garland: null, pattern: 'arabesque', arabic: 'يوم الشهيد', arabicNote: 'Commemoration Day' }),
  'uae-women': T("Emirati Women's Day", 'UAE', { paper: '#fdf9f7', paper2: '#f6ebe8', accent: '#9c2f5e', accent2: '#00732f', accentSoft: '#f3dde7' }, { particles: ['petal'], character: 'flower', garland: 'uae', pattern: 'arabesque', arabic: 'يوم المرأة الإماراتية', arabicNote: "Emirati Women's Day" }),
  'uae-environment': T('UAE National Environment Day', 'UAE', { paper: '#f8fbf5', paper2: '#e8f1e1', accent: '#2e7d32', accent2: '#b08d3a', accentSoft: '#dcecd7' }, { particles: ['greenleaf'], character: 'palm', pattern: 'arabesque', arabic: 'اليوم الوطني للبيئة', arabicNote: 'National Environment Day' }),
  ramadan: T('Ramadan Kareem', 'UAE', { paper: '#fbf8f1', paper2: '#efe7d3', accent: '#b08d3a', accent2: '#1f3a5f', accentSoft: '#efe3c2', heroSky: '#14213d', heroFar: '#1f3358', heroMid: '#2c4672', heroNear: '#0a1222', heroWater: '#1b2c4d' }, { particles: ['star'], character: 'lantern', garland: 'lanterns', hero: 'night', pattern: 'arabesque', arabic: 'رمضان كريم', arabicNote: 'Ramadan Kareem' }),
  eid: T('Eid Mubarak', 'UAE', { paper: '#fbf9f2', paper2: '#eef1e4', accent: '#b08d3a', accent2: '#2e7d5b', accentSoft: '#efe6c8', heroSky: '#1c2b4a', heroFar: '#283d63', heroMid: '#365281', heroNear: '#0d1527', heroWater: '#223659' }, { particles: ['star', 'sparkle'], character: 'crescent', garland: 'lanterns', hero: 'night', pattern: 'arabesque', arabic: 'عيد مبارك', arabicNote: 'Eid Mubarak' }),
  'nyc-uae': T('NYC Meets UAE', 'Special editions', { accent: '#c8102e', accent2: '#00732f', accentSoft: '#f1e3d3' }, { particles: ['sparkle'], character: 'burj', garland: 'uae', pattern: 'arabesque', arabic: 'نيويورك والإمارات', arabicNote: 'New York and the Emirates' }),
  // Special days
  pizza: T('National Pizza Day', 'Special days', { accent: '#c0392b', accent2: '#e0a526', accentSoft: '#f6dccf' }, { particles: ['emoji:🍕'], character: 'pizza', garland: 'bunting', pattern: 'checks' }),
  coffee: T('National Coffee Day', 'Special days', { paper: '#faf6f0', accent: '#6f4e37', accent2: '#1f5fa8', accentSoft: '#eadfd3' }, { particles: ['emoji:☕'], character: 'coffee' }),
  book: T('World Book Day', 'Special days', { accent: '#7b2d26', accent2: '#2f5d50', accentSoft: '#eedbd5' }, { particles: ['emoji:📚'], character: 'book' }),
  movie: T('Movie Day', 'Special days', { accent: '#b3261e', accent2: '#1d1b18', accentSoft: '#f1dcd8', heroSky: '#1b1b22', heroFar: '#2a2a34', heroMid: '#3a3a48', heroNear: '#0c0c10', heroWater: '#22222b' }, { particles: ['emoji:🍿', 'sparkle'], character: 'film', hero: 'night' }),
  pet: T('National Pet Day', 'Special days', { accent: '#d9822b', accent2: '#3a7ca5', accentSoft: '#f6e1cc' }, { particles: ['emoji:🐾'], character: 'dog', garland: 'bunting' }),
  earth: T('Earth Day', 'Special days', { paper: '#f7fbf4', paper2: '#e6f1df', accent: '#2e7d32', accent2: '#1b6fa8', accentSoft: '#dbeed6', heroSky: '#e2f1e4', heroFar: '#c6e2c9', heroMid: '#9fcca6', heroNear: '#24452b', heroWater: '#bcdcea' }, { particles: ['greenleaf', 'butterfly'], character: 'globe' }),
  women: T("International Women's Day", 'Special days', { accent: '#7b3fa0', accent2: '#2a8c6a', accentSoft: '#ecdff3' }, { particles: ['petal'], character: 'flower', garland: 'bunting' }),
  music: T('World Music Day', 'Special days', { accent: '#5b2a86', accent2: '#e0a526', accentSoft: '#e7dcf0' }, { particles: ['emoji:🎵', 'emoji:🎶'], character: 'note' }),
  food: T('World Food Day', 'Special days', { accent: '#c25b1a', accent2: '#3f8a3a', accentSoft: '#f4dfcc' }, { particles: ['emoji:🥨', 'emoji:🥯'], character: 'bowl', garland: 'bunting' }),
};
export const PARTICLE_TYPES = ['snow', 'leaf', 'greenleaf', 'heart', 'petal', 'butterfly', 'bubble', 'confetti', 'sparkle', 'star', 'bat'];

// Merge Theme Studio custom themes and per-theme overrides into the registry.
export function registry(config = {}) {
  const all = {};
  for (const [id, t] of Object.entries(THEMES)) all[id] = JSON.parse(JSON.stringify(t));
  for (const c of config.custom_themes || []) {
    const parent = all[c.base] || all.classic;
    all[c.id] = { ...JSON.parse(JSON.stringify(parent)), name: c.name, group: 'Custom', custom: true,
      colors: { ...parent.colors, ...(c.colors || {}) }, particles: c.particles ?? parent.particles,
      character: c.character !== undefined ? c.character : parent.character, garland: c.garland !== undefined ? c.garland : parent.garland,
      pattern: c.pattern || parent.pattern, banner: c.banner || '', arabic: c.arabic ?? parent.arabic, assets: c.assets || [] };
  }
  for (const [id, o] of Object.entries(config.theme_overrides || {})) {
    if (!all[id]) continue;
    const t = all[id];
    if (o.colors) t.colors = { ...t.colors, ...o.colors };
    if (o.particles) t.particles = o.particles;
    if (o.character !== undefined) t.character = o.character;
    if (o.garland !== undefined) t.garland = o.garland;
    if (o.assets) t.assets = o.assets;
  }
  return all;
}

// Decide today's edition. Returns { themeId, theme, reason, main, others, extras, season, date }.
export function resolveTheme(content, config = {}, now = new Date(), opts = {}) {
  const reg = registry(config);
  const forced = opts.date || null; // preview a date (Theme Studio)
  const nyDate = forced || localDate(NY, now);
  const occasions = activeOccasions(content.occasions || [], now, config, forced)
    .filter((o) => !(config.disabled_occasions || []).includes(o.id));
  const season = seasonFor(content.seasons || [], nyDate);
  const result = { date: nyDate, occasions, season, extras: [], reason: '', others: [] };
  const pick = (id, reason, main = null) => Object.assign(result, { themeId: reg[id] ? id : 'classic', theme: reg[id] || reg.classic, reason, main });

  if (opts.themeId) return pick(opts.themeId, 'Preview');
  if (config.manual_theme) {
    pick(config.manual_theme, 'Chosen manually in Theme Studio (overrides the calendar)');
    result.others = occasions;
    return result;
  }
  if (config.auto_schedule === false) return pick('classic', 'Automatic scheduling is off');
  const scheduled = activeSchedule(config.schedule, now, forced);
  if (scheduled.length) {
    const s = scheduled[scheduled.length - 1];
    pick(s.theme, `Scheduled in Theme Studio${s.label ? `: ${s.label}` : ''} (${s.start} to ${s.end || s.start})`);
    result.others = occasions;
    result.scheduled = s;
  } else if (occasions.length) {
    const chosen = (config.day_choices || {})[nyDate];
    const main = (chosen && occasions.find((o) => o.id === chosen.main)) || occasions[0];
    pick(main.theme, chosen ? 'Main occasion chosen in Theme Studio' : 'Automatic: highest-priority occasion today', main);
    result.others = occasions.filter((o) => o !== main);
    const combine = chosen ? chosen.combine : config.conflict_mode === 'combine';
    if (combine) result.extras = result.others.map((o) => reg[o.theme]).filter(Boolean);
  } else if (season) {
    pick(season.theme, 'Automatic: season');
  } else {
    pick('classic', 'Automatic: no occasion today');
  }
  return result;
}

// ---- apply to the page --------------------------------------------------------------------------
export function applyTheme(resolved, config = {}, root = document.documentElement) {
  const t = resolved.theme, c = t.colors;
  const vars = { '--paper': c.paper, '--paper-2': c.paper2, '--ink': c.ink, '--ink-2': c.ink2, '--muted': c.muted, '--rule': c.rule,
    '--accent': c.accent, '--accent-2': c.accent2, '--accent-soft': c.accentSoft, '--hero-sky': c.heroSky, '--hero-far': c.heroFar,
    '--hero-mid': c.heroMid, '--hero-near': c.heroNear, '--hero-water': c.heroWater, '--pattern': PATTERNS[t.pattern] || 'none' };
  for (const [k, v] of Object.entries(vars)) root.style.setProperty(k, v);
  root.dataset.theme = resolved.themeId;
  root.dataset.group = t.group;
}

export function decorations(resolved, config = {}) {
  const t = resolved.theme;
  const fx = config.effects || {};
  const show = (key) => fx[key] !== false;
  const characters = [];
  if (show('characters') && t.character !== 'none') {
    if (t.character && String(t.character).startsWith('asset:')) characters.push(`<img src="${t.character.slice(6)}" alt="">`);
    else if (t.character) characters.push(character(t.character));
    for (const x of resolved.extras || []) if (x.character && !String(x.character).startsWith('asset:')) characters.push(character(x.character));
  }
  for (const a of (show('assets') ? (t.assets || []) : [])) characters.push(`<img src="${a}" alt="">`);
  const garlandKind = show('garland') ? t.garland : null;
  return { characters, garland: garlandKind ? garland(garlandKind) : '', particles: particleList(resolved, config) };
}

export function particleList(resolved, config = {}) {
  const fx = config.effects || {};
  if (fx.particles === false) return [];
  const list = [...(resolved.theme.particles || [])];
  for (const x of resolved.extras || []) for (const p of x.particles || []) if (!list.includes(p)) list.push(p);
  return list.filter((p) => (fx.types || {})[p.startsWith('emoji:') ? 'emoji' : p] !== false);
}

// ---- particles (canvas, paused when off-screen or when motion is off) -----------------------------
export class Particles {
  constructor(canvas) { this.canvas = canvas; this.ctx = canvas.getContext('2d'); this.items = []; this.types = []; this.running = false; this.resize = this.resize.bind(this); this.tick = this.tick.bind(this); addEventListener('resize', this.resize); this.resize(); }
  resize() { const r = devicePixelRatio || 1; this.w = innerWidth; this.h = innerHeight; this.canvas.width = this.w * r; this.canvas.height = this.h * r; this.ctx.setTransform(r, 0, 0, r, 0, 0); }
  set(types, density = 1) {
    this.types = types;
    const n = types.length ? Math.round(Math.min(46, this.w / 32) * density) : 0;
    this.items = Array.from({ length: n }, () => this.spawn(true));
    if (n && !this.running) { this.running = true; requestAnimationFrame(this.tick); }
    if (!n) { this.running = false; this.ctx.clearRect(0, 0, this.w, this.h); }
  }
  stop() { this.set([]); }
  spawn(anywhere) {
    const type = this.types[Math.floor(Math.random() * this.types.length)];
    const up = type === 'bubble' || type === 'sparkle';
    return { type, x: Math.random() * this.w, y: anywhere ? Math.random() * this.h : (up ? this.h + 20 : -20), r: 4 + Math.random() * 8,
      vy: (up ? -1 : 1) * (0.3 + Math.random() * 0.9) * (type === 'snow' ? 0.8 : 1), vx: (Math.random() - 0.5) * 0.6, a: Math.random() * 6.28, va: (Math.random() - 0.5) * 0.04,
      hue: ['#d9262c', '#f4c542', '#2a78d6', '#1baf7a', '#e87ba4', '#6250d6'][Math.floor(Math.random() * 6)] };
  }
  tick() {
    if (!this.running) return;
    const { ctx } = this; ctx.clearRect(0, 0, this.w, this.h);
    const styles = getComputedStyle(document.documentElement);
    const accent = styles.getPropertyValue('--accent').trim(), accent2 = styles.getPropertyValue('--accent-2').trim();
    for (let i = 0; i < this.items.length; i++) {
      const p = this.items[i];
      p.x += p.vx + Math.sin(p.a) * 0.4; p.y += p.vy; p.a += p.va;
      if (p.y > this.h + 30 || p.y < -40 || p.x < -40 || p.x > this.w + 40) { this.items[i] = this.spawn(false); continue; }
      ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.a); ctx.globalAlpha = 0.75;
      draw(ctx, p, accent, accent2);
      ctx.restore();
    }
    requestAnimationFrame(this.tick);
  }
}

function draw(ctx, p, accent, accent2) {
  const r = p.r;
  switch (p.type) {
    case 'snow': ctx.fillStyle = '#fff'; ctx.strokeStyle = 'rgba(80,110,140,.35)'; ctx.beginPath(); ctx.arc(0, 0, r * 0.45, 0, 6.28); ctx.fill(); ctx.stroke(); break;
    case 'leaf': ctx.fillStyle = ['#c0552a', '#d98a2b', '#a8471a', '#c9a227'][Math.floor(p.r) % 4]; ctx.beginPath(); ctx.moveTo(0, -r); ctx.quadraticCurveTo(r, 0, 0, r); ctx.quadraticCurveTo(-r, 0, 0, -r); ctx.fill(); break;
    case 'heart': ctx.fillStyle = p.r > 8 ? accent : '#f08aa0'; ctx.beginPath(); ctx.moveTo(0, r * 0.6); ctx.bezierCurveTo(-r * 1.2, -r * 0.2, -r * 0.5, -r, 0, -r * 0.35); ctx.bezierCurveTo(r * 0.5, -r, r * 1.2, -r * 0.2, 0, r * 0.6); ctx.fill(); break;
    case 'greenleaf': ctx.fillStyle = ['#3f8a3a', '#6aa84f', '#2e7d32'][Math.floor(p.r) % 3]; ctx.beginPath(); ctx.moveTo(0, -r); ctx.quadraticCurveTo(r, 0, 0, r); ctx.quadraticCurveTo(-r, 0, 0, -r); ctx.fill(); break;
    case 'petal': ctx.fillStyle = '#f6b8c8'; ctx.beginPath(); ctx.ellipse(0, 0, r * 0.5, r * 0.85, 0, 0, 6.28); ctx.fill(); break;
    case 'butterfly': { ctx.fillStyle = accent2; const f = Math.abs(Math.sin(p.a * 6)); ctx.beginPath(); ctx.ellipse(-r * 0.5 * f, 0, r * 0.6 * f, r * 0.8, 0, 0, 6.28); ctx.ellipse(r * 0.5 * f, 0, r * 0.6 * f, r * 0.8, 0, 0, 6.28); ctx.fill(); break; }
    case 'bubble': ctx.strokeStyle = accent2; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(0, 0, r * 0.8, 0, 6.28); ctx.stroke(); break;
    case 'confetti': ctx.fillStyle = p.hue; ctx.fillRect(-r * 0.3, -r * 0.6, r * 0.6, r * 1.2); break;
    case 'sparkle': ctx.fillStyle = '#f4c542'; ctx.beginPath(); for (let k = 0; k < 4; k++) { ctx.rotate(Math.PI / 2); ctx.lineTo(0, -r * 0.9); ctx.lineTo(r * 0.2, -r * 0.2); } ctx.fill(); break;
    case 'star': ctx.fillStyle = '#f4c542'; ctx.beginPath(); for (let k = 0; k < 5; k++) { ctx.lineTo(0, -r * 0.8); ctx.rotate(Math.PI / 5); ctx.lineTo(0, -r * 0.35); ctx.rotate(Math.PI / 5); } ctx.fill(); break;
    case 'bat': { ctx.fillStyle = '#2a1d3a'; const w = 0.6 + 0.4 * Math.abs(Math.sin(p.a * 8)); ctx.beginPath(); ctx.moveTo(0, 0); ctx.quadraticCurveTo(-r, -r * w, -r * 1.6, 0); ctx.quadraticCurveTo(-r, -r * 0.2, -r * 0.4, r * 0.3); ctx.lineTo(0, 0); ctx.quadraticCurveTo(r, -r * w, r * 1.6, 0); ctx.quadraticCurveTo(r, -r * 0.2, r * 0.4, r * 0.3); ctx.fill(); break; }
    default:
      if (p.type.startsWith('emoji:')) { ctx.font = `${Math.round(r * 2.2)}px serif`; ctx.textAlign = 'center'; ctx.fillText(p.type.slice(6), 0, r * 0.7); }
  }
}
