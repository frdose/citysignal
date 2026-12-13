// Edition calendar: which occasions are active on a date, in the right time zone.
// NYC occasions use the New York date, UAE occasions the Dubai date (see content/occasions.json).
// Hijri dates use the browser's built-in Umm al-Qura calendar (Intl, free, no API), with manual
// adjustments and exact-date overrides from Theme Studio for official UAE announcements.

export const NY = 'America/New_York';
export const DUBAI = 'Asia/Dubai';
const DAY = 86400000;

// ---- plain dates (YYYY-MM-DD strings, no time zone) -------------------------------------------
export function localDate(tz, now = new Date()) {
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' })
    .formatToParts(now).reduce((o, p) => (o[p.type] = p.value, o), {});
  return `${parts.year}-${parts.month}-${parts.day}`;
}
export const toUTC = (iso) => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10));
export const fromUTC = (ms) => new Date(ms).toISOString().slice(0, 10);
export const addDays = (iso, n) => fromUTC(toUTC(iso) + n * DAY);
export const daysBetween = (a, b) => Math.round((toUTC(b) - toUTC(a)) / DAY);
const ymd = (y, m, d) => `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;

export function formatLong(iso, locale = 'en-US') {
  return new Date(toUTC(iso)).toLocaleDateString(locale, { timeZone: 'UTC', weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' });
}

// ---- rules -------------------------------------------------------------------------------------
function nthWeekday(year, month, weekday, n) {
  if (n > 0) {
    const first = new Date(Date.UTC(year, month - 1, 1)).getUTCDay();
    return ymd(year, month, 1 + ((weekday - first + 7) % 7) + (n - 1) * 7);
  }
  const lastDay = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const last = new Date(Date.UTC(year, month - 1, lastDay)).getUTCDay();
  return ymd(year, month, lastDay - ((last - weekday + 7) % 7));
}

export function easter(year) { // Anonymous Gregorian algorithm (Meeus/Jones/Butcher)
  const a = year % 19, b = Math.floor(year / 100), c = year % 100, d = Math.floor(b / 4), e = b % 4;
  const f = Math.floor((b + 8) / 25), g = Math.floor((b - f + 1) / 3), h = (19 * a + b - d - g + 15) % 30;
  const i = Math.floor(c / 4), k = c % 4, l = (32 + 2 * e + 2 * i - h - k) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451);
  const month = Math.floor((h + l - 7 * m + 114) / 31), day = ((h + l - 7 * m + 114) % 31) + 1;
  return ymd(year, month, day);
}

let hijriFormatter = null;
export function hijriParts(iso) {
  try {
    hijriFormatter = hijriFormatter || new Intl.DateTimeFormat('en-u-ca-islamic-umalqura', { timeZone: 'UTC', day: 'numeric', month: 'numeric', year: 'numeric' });
    const p = hijriFormatter.formatToParts(new Date(toUTC(iso))).reduce((o, x) => (o[x.type] = x.value, o), {});
    return { year: parseInt(p.year, 10), month: parseInt(p.month, 10), day: parseInt(p.day, 10) };
  } catch (e) { return null; }
}
const hijriCache = {};
export function hijriToGregorian(year, hMonth, hDay) {
  // Every Gregorian year contains each Hijri month at most twice; return all matches in [year-1, year+1].
  const key = `${year}|${hMonth}|${hDay}`;
  if (hijriCache[key]) return hijriCache[key];
  const out = [];
  for (let iso = `${year - 1}-12-01`; iso <= `${year + 1}-01-31`; iso = addDays(iso, 1)) {
    const h = hijriParts(iso);
    if (h && h.month === hMonth && h.day === hDay) out.push(iso);
  }
  return (hijriCache[key] = out);
}

// The [start, end] windows of an occasion that could contain `date` (inclusive, local dates).
export function occasionWindows(o, date, config = {}) {
  const year = +date.slice(0, 4);
  const override = (config.occasion_overrides || {})[o.id];
  if (override && override.start) {
    return [[override.start, override.end || override.start, override.start]];
  }
  const starts = [];
  const r = o.rule;
  for (const y of [year - 1, year, year + 1]) {
    if (r.type === 'fixed') starts.push([ymd(y, r.month, r.day), 1]);
    else if (r.type === 'nth_weekday') starts.push([nthWeekday(y, r.month, r.weekday, r.n), 1]);
    else if (r.type === 'easter') starts.push([easter(y), 1]);
    else if (r.type === 'range') starts.push([`${y}-${r.start}`, daysBetween(`${y}-${r.start}`, `${r.end < r.start ? y + 1 : y}-${r.end}`) + 1]);
  }
  if (r.type === 'hijri') {
    const adjust = ((config.hijri_adjust || {})[o.id] ?? (config.hijri_adjust || {}).all ?? 0) | 0;
    for (const s of hijriToGregorian(year, r.month, r.day)) {
      // Stop at the end of the Hijri month (Ramadan can have 29 or 30 days) or after `length` days.
      let len = 1;
      while (len < (r.length || 1)) { const h = hijriParts(addDays(s, len)); if (!h || h.month !== r.month) break; len++; }
      starts.push([addDays(s, adjust), len]);
    }
  }
  return starts.map(([s, len]) => [addDays(s, -(o.before || 0)), addDays(s, (len - 1) + (o.after || 0)), s]);
}

// All occasions active today (each evaluated in its own time zone), highest priority first.
export function activeOccasions(occasions, now, config = {}, forcedDate = null) {
  const out = [];
  for (const o of occasions) {
    const date = forcedDate || localDate(o.tz || NY, now);
    for (const [start, end, main] of occasionWindows(o, date, config)) {
      if (start <= date && date <= end) {
        out.push({ ...o, date, start, end, mainDay: main, isMainDay: date === main, daysToMain: daysBetween(date, main) });
        break;
      }
    }
  }
  return out.sort((a, b) => (b.priority - a.priority) || (Math.abs(a.daysToMain) - Math.abs(b.daysToMain)));
}

// Occasions coming up in the next `horizon` days (for the countdown strip).
export function upcomingOccasions(occasions, now, config = {}, horizon = 21, forcedDate = null) {
  const out = [];
  for (const o of occasions) {
    const date = forcedDate || localDate(o.tz || NY, now);
    let best = null;
    for (const [, , main] of occasionWindows(o, date, config)) {
      const d = daysBetween(date, main);
      if (d > 0 && d <= horizon && (best === null || d < best.days)) best = { ...o, days: d, mainDay: main };
    }
    if (best) out.push(best);
  }
  return out.sort((a, b) => a.days - b.days);
}

export function seasonFor(seasons, date) {
  const md = date.slice(5);
  for (const s of seasons) {
    const inside = s.start <= s.end ? (md >= s.start && md <= s.end) : (md >= s.start || md <= s.end);
    if (inside) return s;
  }
  return null;
}

// Scheduled themes from Theme Studio: [{theme, start, end, tz, label}]
export function activeSchedule(schedule, now, forcedDate = null) {
  return (schedule || []).filter((s) => {
    const date = forcedDate || localDate(s.tz || NY, now);
    return s.start <= date && date <= (s.end || s.start);
  });
}

// ---- deterministic randomness: the same puzzle for everyone on the same day ------------------
export function hashString(text) {
  let h = 1779033703 ^ text.length;
  for (let i = 0; i < text.length; i++) { h = Math.imul(h ^ text.charCodeAt(i), 3432918353); h = (h << 13) | (h >>> 19); }
  return () => { h = Math.imul(h ^ (h >>> 16), 2246822507); h = Math.imul(h ^ (h >>> 13), 3266489909); return (h ^= h >>> 16) >>> 0; };
}
export function seededRandom(seedText) {
  let a = hashString(seedText)();
  return () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
export function shuffle(list, rand) {
  const a = list.slice();
  for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rand() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}
