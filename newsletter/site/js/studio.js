// Theme Studio: manage the newsletter's look without touching code.
// Work happens on a draft (kept in this browser). The preview updates live; Publish makes it the site's config.
import { THEMES, registry, resolveTheme, PARTICLE_TYPES } from './themes.js';
import { CHARACTERS } from './art.js';
import { localDate, NY, DUBAI, addDays, activeOccasions, occasionWindows } from './calendar.js';
import { withDefaults, loadPublished, publishLocal, clearLocal } from './config.js';

const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const DRAFT = 'gmny_studio_draft';
const GARLANDS = ['', 'lights', 'bunting', 'uae', 'leaves', 'hearts', 'lanterns', 'stars'];
const PATTERN_NAMES = ['none', 'dots', 'checks', 'arabesque'];
const S = { published: null, draft: null, content: null, previewDate: null, previewTheme: null, frameReady: false, tab: 'theme', editTheme: null };

// Listen before anything else: the preview page announces itself as soon as it has rendered.
addEventListener('message', (ev) => {
  if (ev.origin === location.origin && ev.data && ev.data.type === 'gmny-ready') { S.frameReady = true; if (S.booted) push(); }
});

async function boot() {
  const occ = await (await fetch('content/occasions.json', { cache: 'no-store' })).json();
  S.content = { occasions: occ.occasions, seasons: occ.seasons };
  S.published = await loadPublished();
  let draft = null; try { draft = JSON.parse(localStorage.getItem(DRAFT)); } catch { draft = null; }
  S.draft = withDefaults(draft || S.published);
  S.editTheme = resolveTheme(S.content, S.draft).themeId;
  $('#preview-date').value = localDate(NY);
  $('#preview-date').addEventListener('change', (e) => { S.previewDate = e.target.value || null; push(); });
  $('#today').addEventListener('click', () => { $('#preview-date').value = localDate(NY); S.previewDate = null; push(); });
  document.querySelectorAll('.devices .mini').forEach((b) => b.addEventListener('click', () => {
    document.querySelectorAll('.devices .mini').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    $('#frame').style.width = b.dataset.w;
  }));
  S.booted = true;
  $('#frame').contentWindow.postMessage({ type: 'gmny-ping' }, location.origin); // in case the preview loaded first
  renderTabs(); renderPane(); status(); push();
}

// ---- state ------------------------------------------------------------------------------------------
let timer = null;
function changed(rerender = true) {
  try { localStorage.setItem(DRAFT, JSON.stringify(S.draft)); } catch { /* ignore */ }
  if (rerender) renderPane();
  status();
  clearTimeout(timer); timer = setTimeout(push, 120);
}
function push() {
  if (!S.frameReady || !S.booted) return;
  $('#frame').contentWindow.postMessage({ type: 'gmny-preview', config: S.draft, date: S.previewDate, themeId: S.previewTheme }, location.origin);
  const r = resolveTheme(S.content, S.draft, new Date(), { date: S.previewDate, themeId: S.previewTheme });
  $('#preview-reason').textContent = `${r.date}: ${r.theme.name} — ${r.reason}`;
}
function status(msg, cls = '') {
  const dirty = JSON.stringify({ ...S.draft, published_at: null }) !== JSON.stringify({ ...S.published, published_at: null });
  $('#status').innerHTML = msg ? `<span class="${cls}">${esc(msg)}</span>` : dirty ? '● Unpublished changes (draft saved in this browser)' : `✓ Matches the published config${S.published.published_at ? ` (${esc(S.published.published_at.replace('T', ' ').slice(0, 16))} UTC)` : ''}`;
}
const reg = () => registry(S.draft);
const themeOptions = (selected, allowNone = false) => {
  const r = reg(), groups = {};
  for (const [id, t] of Object.entries(r)) (groups[t.group] = groups[t.group] || []).push([id, t]);
  return (allowNone ? '<option value="">—</option>' : '') + Object.entries(groups).map(([g, list]) => `<optgroup label="${esc(g)}">${list.map(([id, t]) => `<option value="${id}" ${id === selected ? 'selected' : ''}>${esc(t.name)}</option>`).join('')}</optgroup>`).join('');
};

// ---- tabs -------------------------------------------------------------------------------------------
const TABS = [['theme', 'Theme'], ['effects', 'Animations & decorations'], ['colors', 'Colors'], ['custom', 'Custom themes'], ['schedule', 'Schedule'], ['calendar', 'Occasions & Hijri'], ['assets', 'Assets'], ['publish', 'Publish']];
function renderTabs() {
  $('#tabs').innerHTML = TABS.map(([id, l]) => `<button role="tab" data-tab="${id}" aria-selected="${id === S.tab}">${l}</button>`).join('');
  $('#tabs').onclick = (e) => { const b = e.target.closest('button'); if (!b) return; S.tab = b.dataset.tab; renderTabs(); renderPane(); };
}
function renderPane() {
  const fn = { theme: paneTheme, effects: paneEffects, colors: paneColors, custom: paneCustom, schedule: paneSchedule, calendar: paneCalendar, assets: paneAssets, publish: panePublish }[S.tab];
  $('#panes').innerHTML = `<div class="pane">${fn.html()}</div>`;
  fn.bind && fn.bind($('#panes .pane'));
}

// ---- Theme ------------------------------------------------------------------------------------------
const paneTheme = {
  html() {
    const d = S.draft, r = reg();
    const auto = resolveTheme(S.content, { ...d, manual_theme: null }, new Date());
    const groups = {};
    for (const [id, t] of Object.entries(r)) (groups[t.group] = groups[t.group] || []).push([id, t]);
    return `<div class="box"><h3>Which edition is live?</h3>
      <label class="row"><input type="radio" name="mode" value="auto" ${!d.manual_theme ? 'checked' : ''}> Automatic — follow the calendar</label>
      <label class="row"><input type="radio" name="mode" value="manual" ${d.manual_theme ? 'checked' : ''}> Manual — always show the theme picked below</label>
      <p class="help">Manual selection always overrides automatic scheduling. Today the calendar would pick <b>${esc(auto.theme.name)}</b> (${esc(auto.reason)}).</p>
      <label class="row"><input type="checkbox" id="auto-on" ${d.auto_schedule !== false ? 'checked' : ''}> Automatic scheduling on (off = classic edition unless a theme is chosen manually)</label>
      <div class="btns"><button class="btn ghost" id="classic">↺ Return to the classic theme</button></div></div>
      <div class="box"><h3>Pick a theme ${d.manual_theme ? '' : '<small>(click to preview; choose Manual to make it live)</small>'}</h3>
      <div class="theme-grid">${Object.entries(groups).map(([g, list]) => `<span class="group-label">${esc(g)}</span>${list.map(([id, t]) => `<button class="theme-opt" data-id="${id}" aria-pressed="${(d.manual_theme || S.previewTheme) === id}"><span class="swatch" style="background:linear-gradient(135deg,${t.colors.paper} 0 40%,${t.colors.accent} 40% 70%,${t.colors.accent2} 70%)"></span>${esc(t.name)}</button>`).join('')}`).join('')}</div>
      ${S.previewTheme && !d.manual_theme ? `<div class="btns"><button class="btn" id="make-live">Make “${esc(r[S.previewTheme].name)}” the manual theme</button><button class="btn ghost" id="stop-preview">Stop previewing</button></div>` : ''}</div>`;
  },
  bind(el) {
    el.querySelectorAll('input[name=mode]').forEach((i) => i.addEventListener('change', () => {
      S.draft.manual_theme = i.value === 'manual' ? (S.previewTheme || resolveTheme(S.content, S.draft).themeId) : null;
      S.previewTheme = null; changed();
    }));
    $('#auto-on', el).addEventListener('change', (e) => { S.draft.auto_schedule = e.target.checked; changed(); });
    $('#classic', el).addEventListener('click', () => { S.draft.manual_theme = null; S.draft.auto_schedule = false; S.previewTheme = null; changed(); status('Classic theme: manual theme cleared and automatic scheduling switched off. Publish to apply.', 'ok'); });
    el.querySelectorAll('.theme-opt').forEach((b) => b.addEventListener('click', () => {
      if (S.draft.manual_theme) S.draft.manual_theme = b.dataset.id; else S.previewTheme = b.dataset.id;
      S.editTheme = b.dataset.id; changed();
    }));
    $('#make-live', el)?.addEventListener('click', () => { S.draft.manual_theme = S.previewTheme; S.previewTheme = null; changed(); });
    $('#stop-preview', el)?.addEventListener('click', () => { S.previewTheme = null; changed(); });
  },
};

// ---- Effects ----------------------------------------------------------------------------------------
const paneEffects = {
  html() {
    const fx = S.draft.effects, t = S.editTheme, th = reg()[t], o = S.draft.theme_overrides[t] || {};
    const sw = (k, label) => `<label class="row"><input type="checkbox" data-fx="${k}" ${fx[k] !== false ? 'checked' : ''}> ${label}</label>`;
    return `<div class="box"><h3>Site-wide switches</h3>
      ${sw('animations', 'Animations (master switch: falling effects, bobbing characters, twinkling lights)')}${sw('particles', 'Falling and floating effects')}${sw('characters', 'Decorative characters in the corner')}${sw('garland', 'Garlands under the masthead')}${sw('assets', 'Uploaded decorative images')}
      <label class="stack">Effect density <input type="range" min="0.3" max="1.8" step="0.1" id="density" value="${fx.density ?? 1}"></label>
      <p class="help">Readers can also turn animations off for themselves, and the site respects the “reduce motion” system setting.</p></div>
      <div class="box"><h3>Turn individual effects on or off</h3><div class="chips">${[...PARTICLE_TYPES, 'emoji'].map((p) => `<label><input type="checkbox" data-type="${p}" ${(fx.types || {})[p] !== false ? 'checked' : ''}> ${p === 'emoji' ? 'emoji (pizza, coffee…)' : p}</label>`).join('')}</div></div>
      <div class="box"><h3>Decorations for a theme</h3><label class="stack">Theme <select id="edit-theme">${themeOptions(t)}</select></label>
      <label class="stack">Corner character <select id="character"><option value="none" ${th.character === 'none' || !th.character ? 'selected' : ''}>None</option>${CHARACTERS.map((c) => `<option ${th.character === c ? 'selected' : ''}>${c}</option>`).join('')}${S.draft.assets.map((a) => `<option value="asset:${esc(a.url)}" ${th.character === `asset:${a.url}` ? 'selected' : ''}>Image: ${esc(a.name)}</option>`).join('')}</select></label>
      <label class="stack">Garland <select id="garland">${GARLANDS.map((g) => `<option value="${g}" ${(th.garland || '') === g ? 'selected' : ''}>${g || 'None'}</option>`).join('')}</select></label>
      <div class="stack" style="font-weight:600;font-size:12.5px">Effects in this theme</div><div class="chips">${[...PARTICLE_TYPES, 'emoji:🍕', 'emoji:☕', 'emoji:🎵', 'emoji:🐾', 'emoji:📚', 'emoji:🍿', 'emoji:🎈', 'emoji:🌙'].map((p) => `<label><input type="checkbox" data-tp="${p}" ${(th.particles || []).includes(p) ? 'checked' : ''}> ${p.replace('emoji:', '')}</label>`).join('')}</div>
      <label class="stack">Extra decorative images<select id="extra" multiple size="${Math.min(5, Math.max(2, S.draft.assets.length))}">${S.draft.assets.map((a) => `<option value="${esc(a.url)}" ${(th.assets || []).includes(a.url) ? 'selected' : ''}>${esc(a.name)}</option>`).join('')}</select></label>
      ${S.draft.assets.length ? '' : '<p class="help">Upload images in the Assets tab to use them here.</p>'}
      <div class="btns">${Object.keys(o).length ? '<button class="btn ghost" id="reset-deco">Reset this theme to its defaults</button>' : ''}</div></div>`;
  },
  bind(el) {
    const fx = S.draft.effects;
    el.querySelectorAll('[data-fx]').forEach((i) => i.addEventListener('change', () => { fx[i.dataset.fx] = i.checked; changed(false); }));
    $('#density', el).addEventListener('change', (e) => { fx.density = +e.target.value; changed(false); });
    el.querySelectorAll('[data-type]').forEach((i) => i.addEventListener('change', () => { fx.types = { ...(fx.types || {}), [i.dataset.type]: i.checked }; changed(false); }));
    const ov = () => (S.draft.theme_overrides[S.editTheme] = S.draft.theme_overrides[S.editTheme] || {});
    $('#edit-theme', el).addEventListener('change', (e) => { S.editTheme = e.target.value; S.previewTheme = S.draft.manual_theme ? null : e.target.value; changed(); });
    $('#character', el).addEventListener('change', (e) => { ov().character = e.target.value; changed(false); });
    $('#garland', el).addEventListener('change', (e) => { ov().garland = e.target.value || null; changed(false); });
    el.querySelectorAll('[data-tp]').forEach((i) => i.addEventListener('change', () => { ov().particles = [...el.querySelectorAll('[data-tp]:checked')].map((x) => x.dataset.tp); changed(false); }));
    $('#extra', el).addEventListener('change', (e) => { ov().assets = [...e.target.selectedOptions].map((o) => o.value); changed(false); });
    $('#reset-deco', el)?.addEventListener('click', () => { delete S.draft.theme_overrides[S.editTheme]; changed(); });
  },
};

// ---- Colors -----------------------------------------------------------------------------------------
const COLOR_KEYS = [['accent', 'Accent'], ['accent2', 'Second accent'], ['accentSoft', 'Soft highlight'], ['paper', 'Page background'], ['paper2', 'Card background'], ['ink', 'Text']];
const paneColors = {
  html() {
    const th = reg()[S.editTheme];
    return `<div class="box"><h3>Accent colors</h3><label class="stack">Theme <select id="edit-theme">${themeOptions(S.editTheme)}</select></label>
      <div class="colors">${COLOR_KEYS.map(([k, l]) => `<label><input type="color" data-c="${k}" value="${th.colors[k]}"> ${l}</label>`).join('')}</div>
      <p class="help">Keep text dark on light backgrounds so the newsletter stays readable. Changes preview instantly.</p>
      <div class="btns"><button class="btn ghost" id="reset-colors">Reset colors for this theme</button></div></div>`;
  },
  bind(el) {
    $('#edit-theme', el).addEventListener('change', (e) => { S.editTheme = e.target.value; if (!S.draft.manual_theme) S.previewTheme = e.target.value; changed(); });
    el.querySelectorAll('[data-c]').forEach((i) => i.addEventListener('input', () => {
      if (reg()[S.editTheme].custom) { const c = S.draft.custom_themes.find((x) => x.id === S.editTheme); c.colors = { ...(c.colors || {}), [i.dataset.c]: i.value }; }
      else { const o = (S.draft.theme_overrides[S.editTheme] = S.draft.theme_overrides[S.editTheme] || {}); o.colors = { ...(o.colors || {}), [i.dataset.c]: i.value }; }
      if (!S.draft.manual_theme) S.previewTheme = S.editTheme;
      changed(false);
    }));
    $('#reset-colors', el).addEventListener('click', () => { const o = S.draft.theme_overrides[S.editTheme]; if (o) delete o.colors; changed(); });
  },
};

// ---- Custom themes ----------------------------------------------------------------------------------
const paneCustom = {
  html() {
    const list = S.draft.custom_themes;
    return `<div class="box"><h3>Create a custom theme</h3><p class="help">Start from any theme, then adjust colors, effects and characters. Custom themes are saved with the config and can be scheduled.</p>
      <label class="stack">Name <input type="text" id="c-name" placeholder="e.g. Dubai Shopping Festival"></label>
      <label class="stack">Start from <select id="c-base">${themeOptions('classic')}</select></label>
      <label class="stack">Banner text (optional) <input type="text" id="c-banner" placeholder="Shown in the “Today we're celebrating” banner"></label>
      <label class="stack">Arabic heading (optional) <input type="text" id="c-arabic" dir="rtl" placeholder="مثال"></label>
      <label class="stack">Background pattern <select id="c-pattern">${PATTERN_NAMES.map((p) => `<option>${p}</option>`).join('')}</select></label>
      <div class="btns"><button class="btn" id="c-create">Create theme</button></div></div>
      <div class="box"><h3>Saved custom themes</h3>${list.length ? `<ul class="list">${list.map((c) => `<li><span><b>${esc(c.name)}</b><small>id ${esc(c.id)} · based on ${esc((THEMES[c.base] || {}).name || c.base)}</small></span><span class="btns"><button class="mini" data-edit="${c.id}">Edit look</button><button class="mini" data-del="${c.id}">Delete</button></span></li>`).join('')}</ul>` : '<p class="help">None yet.</p>'}</div>`;
  },
  bind(el) {
    $('#c-create', el).addEventListener('click', () => {
      const name = $('#c-name', el).value.trim();
      if (!name) { status('Give the theme a name first.', 'err'); return; }
      let id = 'custom-' + name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 30);
      while (reg()[id]) id += '-2';
      S.draft.custom_themes.push({ id, name, base: $('#c-base', el).value, colors: {}, banner: $('#c-banner', el).value.trim(), arabic: $('#c-arabic', el).value.trim(), pattern: $('#c-pattern', el).value });
      S.editTheme = id; S.previewTheme = S.draft.manual_theme ? null : id; changed();
      status(`Created “${name}”. Adjust it in Colors and Animations & decorations.`, 'ok');
    });
    el.querySelectorAll('[data-edit]').forEach((b) => b.addEventListener('click', () => { S.editTheme = b.dataset.edit; S.previewTheme = b.dataset.edit; S.tab = 'colors'; renderTabs(); changed(); }));
    el.querySelectorAll('[data-del]').forEach((b) => b.addEventListener('click', () => {
      if (!b.dataset.armed) { b.dataset.armed = 1; b.textContent = 'Click again'; return; }
      const id = b.dataset.del;
      S.draft.custom_themes = S.draft.custom_themes.filter((c) => c.id !== id);
      S.draft.schedule = S.draft.schedule.filter((s) => s.theme !== id);
      if (S.draft.manual_theme === id) S.draft.manual_theme = null;
      if (S.previewTheme === id) S.previewTheme = null;
      changed();
    }));
  },
};

// ---- Schedule ---------------------------------------------------------------------------------------
const paneSchedule = {
  html() {
    const today = localDate(NY);
    const days = Array.from({ length: 90 }, (_, i) => addDays(today, i));
    const conflicts = [];
    for (const d of days) {
      const occ = activeOccasions(S.content.occasions, new Date(), S.draft, d).filter((o) => !(S.draft.disabled_occasions || []).includes(o.id));
      if (occ.length > 1) conflicts.push([d, occ]);
    }
    return `<div class="box"><h3>Schedule a theme for dates</h3><p class="help">Scheduled themes beat the automatic calendar (but not a manual theme). Dates are local to the chosen time zone.</p>
      <label class="stack">Theme <select id="s-theme">${themeOptions('christmas')}</select></label>
      <div class="colors"><label class="stack">From <input type="date" id="s-start" value="${today}"></label><label class="stack">To <input type="date" id="s-end" value="${today}"></label></div>
      <label class="stack">Time zone <select id="s-tz"><option value="${NY}">New York (NYC editions)</option><option value="${DUBAI}">Dubai (UAE editions)</option></select></label>
      <label class="stack">Label (optional) <input type="text" id="s-label" placeholder="e.g. Holiday market week"></label>
      <div class="btns"><button class="btn" id="s-add">Add to schedule</button></div></div>
      <div class="box"><h3>Scheduled</h3>${S.draft.schedule.length ? `<ul class="list">${S.draft.schedule.map((s, i) => `<li><span><b>${esc((reg()[s.theme] || {}).name || s.theme)}</b><small>${esc(s.start)} → ${esc(s.end)} · ${s.tz === DUBAI ? 'Dubai' : 'New York'}${s.label ? ' · ' + esc(s.label) : ''}</small></span><span class="btns"><button class="mini" data-preview="${i}">Preview</button><button class="mini" data-del="${i}">Remove</button></span></li>`).join('')}</ul>` : '<p class="help">Nothing scheduled. The automatic calendar decides.</p>'}</div>
      <div class="box"><h3>Days with more than one occasion (next 90 days)</h3><p class="help">Pick the main theme, or combine decorations. Default rule: <select id="conflict-mode"><option value="priority" ${S.draft.conflict_mode !== 'combine' ? 'selected' : ''}>highest priority wins</option><option value="combine" ${S.draft.conflict_mode === 'combine' ? 'selected' : ''}>combine decorations</option></select></p>
      ${conflicts.length ? conflicts.map(([d, occ]) => { const ch = S.draft.day_choices[d] || {}; return `<div class="conflict"><b>${d}</b><label class="stack">Main occasion <select data-day="${d}">${occ.map((o) => `<option value="${o.id}" ${(ch.main || occ[0].id) === o.id ? 'selected' : ''}>${esc(o.name)}</option>`).join('')}</select></label><label class="row"><input type="checkbox" data-combine="${d}" ${ch.combine ?? (S.draft.conflict_mode === 'combine') ? 'checked' : ''}> Combine decorations</label><button class="mini" data-pday="${d}">Preview this day</button></div>`; }).join('') : '<p class="help">No overlapping occasions coming up.</p>'}</div>`;
  },
  bind(el) {
    $('#s-add', el).addEventListener('click', () => {
      const s = { theme: $('#s-theme', el).value, start: $('#s-start', el).value, end: $('#s-end', el).value || $('#s-start', el).value, tz: $('#s-tz', el).value, label: $('#s-label', el).value.trim() };
      if (!s.start || s.end < s.start) { status('Check the dates: the end must be on or after the start.', 'err'); return; }
      S.draft.schedule.push(s); changed(); status('Added to the schedule. Publish to make it live.', 'ok');
    });
    el.querySelectorAll('[data-del]').forEach((b) => b.addEventListener('click', () => { S.draft.schedule.splice(+b.dataset.del, 1); changed(); }));
    el.querySelectorAll('[data-preview]').forEach((b) => b.addEventListener('click', () => { const s = S.draft.schedule[+b.dataset.preview]; S.previewDate = s.start; S.previewTheme = null; $('#preview-date').value = s.start; push(); }));
    $('#conflict-mode', el).addEventListener('change', (e) => { S.draft.conflict_mode = e.target.value; changed(); });
    el.querySelectorAll('[data-day]').forEach((s) => s.addEventListener('change', () => { const d = s.dataset.day; S.draft.day_choices[d] = { ...(S.draft.day_choices[d] || {}), main: s.value }; changed(false); }));
    el.querySelectorAll('[data-combine]').forEach((c) => c.addEventListener('change', () => { const d = c.dataset.combine; S.draft.day_choices[d] = { main: (S.draft.day_choices[d] || {}).main || el.querySelector(`[data-day="${d}"]`).value, combine: c.checked }; changed(false); }));
    el.querySelectorAll('[data-pday]').forEach((b) => b.addEventListener('click', () => { S.previewDate = b.dataset.pday; S.previewTheme = null; $('#preview-date').value = b.dataset.pday; push(); }));
  },
};

// ---- Occasions & Hijri -------------------------------------------------------------------------------
const paneCalendar = {
  html() {
    const today = localDate(NY), year = +today.slice(0, 4);
    const hijri = S.content.occasions.filter((o) => o.rule.type === 'hijri');
    const next = (o) => {
      const ws = [...occasionWindows(o, `${year}-06-30`, S.draft), ...occasionWindows(o, `${year + 1}-06-30`, S.draft)].filter(([, end]) => end >= today).sort((a, b) => (a[0] < b[0] ? -1 : 1));
      return ws[0] ? `${ws[0][0]} → ${ws[0][1]}` : '—';
    };
    return `<div class="box"><h3>Ramadan & Eid dates (Hijri)</h3><p class="help">Dates come from the Umm al-Qura calendar built into the browser. Moon sighting can move them by a day: shift them, or type the exact dates once the UAE announces them. UAE occasions use Dubai time; NYC occasions use New York time.</p>
      <label class="stack">Shift all Hijri occasions by <select id="h-all">${[-2, -1, 0, 1, 2].map((n) => `<option value="${n}" ${(S.draft.hijri_adjust.all || 0) === n ? 'selected' : ''}>${n > 0 ? '+' : ''}${n} day${Math.abs(n) === 1 ? '' : 's'}</option>`).join('')}</select></label>
      ${hijri.map((o) => { const ov = S.draft.occasion_overrides[o.id] || {}; return `<div class="conflict" style="background:#f4f8f4;border-color:#cfe3d3"><b>${esc(o.name)}</b> · next: <span>${next(o)}</span>
        <label class="stack">Shift this occasion <select data-hadj="${o.id}"><option value="">use the global shift</option>${[-2, -1, 0, 1, 2].map((n) => `<option value="${n}" ${S.draft.hijri_adjust[o.id] === n ? 'selected' : ''}>${n > 0 ? '+' : ''}${n}</option>`).join('')}</select></label>
        <div class="colors"><label class="stack">Official start <input type="date" data-os="${o.id}" value="${esc(ov.start || '')}"></label><label class="stack">Official end <input type="date" data-oe="${o.id}" value="${esc(ov.end || '')}"></label></div>
        ${ov.start ? `<button class="mini" data-oclear="${o.id}">Clear official dates</button>` : ''}</div>`; }).join('')}</div>
      <div class="box"><h3>All occasions</h3><p class="help">Untick an occasion to stop it from changing the theme automatically.</p><ul class="list">${S.content.occasions.map((o) => `<li><label class="row" style="margin:0"><input type="checkbox" data-occ="${o.id}" ${(S.draft.disabled_occasions || []).includes(o.id) ? '' : 'checked'}> <span><b>${esc(o.name)}</b><small>${o.tz === DUBAI ? 'UAE · Dubai time' : 'NYC · New York time'} · priority ${o.priority} · next ${next(o)}</small></span></label><button class="mini" data-pocc="${o.id}">Preview</button></li>`).join('')}</ul></div>`;
  },
  bind(el) {
    $('#h-all', el).addEventListener('change', (e) => { S.draft.hijri_adjust.all = +e.target.value; changed(); });
    el.querySelectorAll('[data-hadj]').forEach((s) => s.addEventListener('change', () => { if (s.value === '') delete S.draft.hijri_adjust[s.dataset.hadj]; else S.draft.hijri_adjust[s.dataset.hadj] = +s.value; changed(); }));
    const setOv = (id, key, v) => { const o = (S.draft.occasion_overrides[id] = S.draft.occasion_overrides[id] || {}); if (v) o[key] = v; else delete o[key]; if (!o.start) delete S.draft.occasion_overrides[id]; changed(); };
    el.querySelectorAll('[data-os]').forEach((i) => i.addEventListener('change', () => setOv(i.dataset.os, 'start', i.value)));
    el.querySelectorAll('[data-oe]').forEach((i) => i.addEventListener('change', () => setOv(i.dataset.oe, 'end', i.value)));
    el.querySelectorAll('[data-oclear]').forEach((b) => b.addEventListener('click', () => { delete S.draft.occasion_overrides[b.dataset.oclear]; changed(); }));
    el.querySelectorAll('[data-occ]').forEach((c) => c.addEventListener('change', () => { const set = new Set(S.draft.disabled_occasions || []); if (c.checked) set.delete(c.dataset.occ); else set.add(c.dataset.occ); S.draft.disabled_occasions = [...set]; changed(false); }));
    el.querySelectorAll('[data-pocc]').forEach((b) => b.addEventListener('click', () => {
      const o = S.content.occasions.find((x) => x.id === b.dataset.pocc), today = localDate(NY), y = +today.slice(0, 4);
      const ws = [...occasionWindows(o, `${y}-06-30`, S.draft), ...occasionWindows(o, `${y + 1}-06-30`, S.draft)].filter(([, end]) => end >= today).sort((a, c) => (a[0] < c[0] ? -1 : 1));
      if (!ws.length) return;
      S.previewDate = ws[0][2] || ws[0][0]; S.previewTheme = null; $('#preview-date').value = S.previewDate; push();
    }));
  },
};

// ---- Assets -----------------------------------------------------------------------------------------
const paneAssets = {
  html() {
    return `<div class="box"><h3>Upload a decorative image</h3><p class="help">PNG, JPEG, GIF, WEBP or SVG up to 2 MB. Uploading needs the newsletter server and the admin token (Publish tab). Use images you own or that are free to use.</p>
      <input type="file" id="a-file" accept="image/png,image/jpeg,image/gif,image/webp,image/svg+xml"><div class="btns"><button class="btn" id="a-upload">Upload</button></div></div>
      <div class="box"><h3>Or use an image already in the site folder or on the web</h3><label class="stack">Name <input type="text" id="a-name" placeholder="e.g. Snowflake"></label><label class="stack">Path or URL <input type="text" id="a-url" placeholder="assets/uploads/snowflake.png"></label><div class="btns"><button class="btn ghost" id="a-add">Add to the library</button></div></div>
      <div class="box"><h3>Library</h3>${S.draft.assets.length ? `<div class="assets">${S.draft.assets.map((a, i) => `<div class="asset"><img src="${esc(a.url)}" alt=""><div>${esc(a.name)}</div><button class="mini" data-del="${i}">Remove</button></div>`).join('')}</div><p class="help">Use library images as corner characters or extra decorations in “Animations & decorations”. Photos can also replace illustrations on Discovery cards by editing <code>content/discovery.json</code> (field <code>photo</code>).</p>` : '<p class="help">No images yet.</p>'}</div>`;
  },
  bind(el) {
    $('#a-upload', el).addEventListener('click', async () => {
      const f = $('#a-file', el).files[0];
      if (!f) { status('Choose an image file first.', 'err'); return; }
      if (f.size > 2 * 1024 * 1024) { status('That image is over 2 MB.', 'err'); return; }
      const data = await new Promise((res) => { const r = new FileReader(); r.onload = () => res(r.result); r.readAsDataURL(f); });
      try {
        const r = await fetch('api/assets', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Admin-Token': token() }, body: JSON.stringify({ name: f.name, data }) });
        const j = await r.json();
        if (!r.ok) throw new Error(j.error || r.status);
        S.draft.assets.push({ name: j.name, url: j.url }); changed(); status('Uploaded. Publish to save it in the config.', 'ok');
      } catch (e) { status(`Upload failed: ${e.message}. Is the newsletter server running and the token correct?`, 'err'); }
    });
    $('#a-add', el).addEventListener('click', () => {
      const url = $('#a-url', el).value.trim(), name = $('#a-name', el).value.trim() || url.split('/').pop();
      if (!url) { status('Enter a path or URL.', 'err'); return; }
      S.draft.assets.push({ name, url }); changed();
    });
    el.querySelectorAll('[data-del]').forEach((b) => b.addEventListener('click', () => { S.draft.assets.splice(+b.dataset.del, 1); changed(); }));
  },
};

// ---- Publish ----------------------------------------------------------------------------------------
const token = () => sessionStorage.getItem('gmny_admin_token') || '';
const panePublish = {
  html() {
    return `<div class="box"><h3>Publish</h3><p class="help">Publishing writes <code>data/theme_config.json</code> on the newsletter server, so every visitor gets the new look. A backup of the previous config is kept in <code>data/theme_config_history/</code>.</p>
      <label class="stack">Admin token <input type="password" id="p-token" value="${esc(token())}" placeholder="printed by python -m newsletter.server"></label>
      <div class="btns"><button class="btn green" id="p-publish">Publish to the site</button><button class="btn ghost" id="p-local">Publish to this browser only</button></div>
      <p class="help">“This browser only” is for trying things without the server: only you will see it. <button class="mini" id="p-clear-local">Stop using the browser-only version</button></p></div>
      <div class="box"><h3>Save and restore</h3><div class="btns"><button class="btn ghost" id="p-export">Download config (JSON)</button><label class="btn ghost" style="display:inline-block">Import config<input type="file" id="p-import" accept="application/json" hidden></label><button class="btn ghost" id="p-discard">Discard draft changes</button></div></div>
      <div class="box"><h3>What happens when</h3><p class="help">Priority: <b>Preview</b> (Studio only) → <b>Manual theme</b> → <b>Scheduled theme</b> → <b>Occasions</b> (highest priority, or your choice for that day) → <b>Season</b> → <b>Classic</b>. NYC occasions follow New York dates; UAE occasions follow Dubai dates.</p></div>`;
  },
  bind(el) {
    $('#p-token', el).addEventListener('change', (e) => sessionStorage.setItem('gmny_admin_token', e.target.value.trim()));
    $('#p-publish', el).addEventListener('click', async () => {
      sessionStorage.setItem('gmny_admin_token', $('#p-token', el).value.trim());
      try {
        const r = await fetch('api/theme-config', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Admin-Token': token() }, body: JSON.stringify({ ...S.draft, published_at: null }) });
        const j = await r.json();
        if (!r.ok) throw new Error(j.error || r.status);
        S.draft.published_at = j.published_at; S.published = withDefaults(JSON.parse(JSON.stringify(S.draft)));
        clearLocal(); changed(false); status(`Published at ${j.published_at.replace('T', ' ').slice(0, 16)} UTC. Visitors will see it on their next visit.`, 'ok');
      } catch (e) { status(`Not published: ${e.message}`, 'err'); }
    });
    $('#p-local', el).addEventListener('click', () => { S.draft.published_at = new Date().toISOString(); publishLocal(S.draft); changed(false); status('Published to this browser only.', 'ok'); });
    $('#p-clear-local', el).addEventListener('click', () => { clearLocal(); status('This browser now shows the server-published version.', 'ok'); });
    $('#p-export', el).addEventListener('click', () => { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(S.draft, null, 1)], { type: 'application/json' })); a.download = 'theme_config.json'; a.click(); });
    $('#p-import', el).addEventListener('change', async (e) => { try { S.draft = withDefaults(JSON.parse(await e.target.files[0].text())); changed(); status('Imported. Review, then publish.', 'ok'); } catch { status('That file is not a valid config.', 'err'); } });
    $('#p-discard', el).addEventListener('click', (e) => {
      if (!e.target.dataset.armed) { e.target.dataset.armed = 1; e.target.textContent = 'Click again to discard'; return; }
      S.draft = withDefaults(JSON.parse(JSON.stringify(S.published))); S.previewTheme = null; localStorage.removeItem(DRAFT); changed();
    });
  },
};

boot();
