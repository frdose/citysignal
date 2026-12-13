// Theme configuration shared by the newsletter and Theme Studio.
// Published config lives in data/theme_config.json (written by the newsletter server when you click Publish).
// Without the server, Studio can publish to this browser only (localStorage) and export the JSON file.
export const DEFAULT_CONFIG = {
  version: 1,
  manual_theme: null,           // a theme id here overrides every automatic rule
  auto_schedule: true,          // false = classic edition unless a theme is chosen manually
  conflict_mode: 'priority',    // 'priority' (highest-priority occasion wins) or 'combine' (add decorations of the others)
  day_choices: {},              // { 'YYYY-MM-DD': { main: occasionId, combine: bool } }
  schedule: [],                 // [{ theme, start, end, tz, label }]
  hijri_adjust: { all: 0 },     // days to shift Hijri-based occasions, per occasion id or 'all'
  occasion_overrides: {},       // { occasionId: { start, end } } exact dates from official announcements
  disabled_occasions: [],
  effects: { animations: true, particles: true, characters: true, garland: true, assets: true, density: 1, types: {} },
  theme_overrides: {},          // { themeId: { colors: {accent, accent2}, particles, character, garland, assets } }
  custom_themes: [],            // [{ id, name, base, colors, particles, character, garland, banner, arabic, assets }]
  assets: [],                   // uploaded/selected decorative assets [{ name, url }]
  nyc_uae_edition: 'auto',      // 'auto' (UAE days), 'on' (feature it every day), 'off' handled as auto placement
  published_at: null,
};
const LOCAL = 'gmny_local_published';

export function withDefaults(c) {
  const out = { ...JSON.parse(JSON.stringify(DEFAULT_CONFIG)), ...(c || {}) };
  out.effects = { ...DEFAULT_CONFIG.effects, ...((c || {}).effects || {}) };
  return out;
}

export async function loadPublished() {
  try {
    const r = await fetch('data/theme_config.json', { cache: 'no-store' });
    if (r.ok) return withDefaults(await r.json());
  } catch { /* no server config */ }
  return withDefaults({});
}

export async function loadConfig() {
  const server = await loadPublished();
  let local = null;
  try { local = JSON.parse(localStorage.getItem(LOCAL)); } catch { local = null; }
  if (local && (!server.published_at || (local.published_at || '') > server.published_at)) return withDefaults(local);
  return server;
}

export function publishLocal(config) { localStorage.setItem(LOCAL, JSON.stringify(config)); }
export function clearLocal() { localStorage.removeItem(LOCAL); }
