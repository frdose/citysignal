// Good Morning, New York! - page assembly.
import { localDate, formatLong, upcomingOccasions, seededRandom, shuffle, NY, DUBAI } from './calendar.js';
import { resolveTheme, applyTheme, decorations, Particles } from './themes.js';
import { skyline, discoveryArt } from './art.js';
import { esc, num, signed, hbars, segmented, lineChart, dailyColumns, matrix, monthLong, sparkline, SLOTS } from './charts.js';
import { generateCrossword, renderCrossword, pickTrivia, renderQuiz, renderMystery, renderGuessBorough, renderProgress, progress } from './games.js';
import { loadConfig } from './config.js';

const $ = (s, el = document) => el.querySelector(s);
const params = new URLSearchParams(location.search);
const PREVIEW = params.has('preview');
const state = { edition: null, content: {}, config: {}, particles: null, previewDate: params.get('date'), previewTheme: params.get('theme') };

async function getJSON(path) {
  const r = await fetch(path, { cache: 'no-store' });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

async function boot() {
  try {
    const [edition, occasions, trivia, crossword, hoods, discovery, thoughts, uae, config] = await Promise.all([
      getJSON('data/edition.json'), getJSON('content/occasions.json'), getJSON('content/trivia.json'), getJSON('content/crossword.json'),
      getJSON('content/neighborhoods.json'), getJSON('content/discovery.json'), getJSON('content/thoughts.json'), getJSON('content/nyc_meets_uae.json'), loadConfig(),
    ]);
    Object.assign(state, { edition, config });
    state.content = { occasions: occasions.occasions, seasons: occasions.seasons, trivia: trivia.questions, words: crossword.words, hoods: hoods.neighborhoods, discovery: discovery.items, thoughts: thoughts.thoughts, uae };
  } catch (e) {
    $('#app').innerHTML = `<div class="wrap"><p class="error">The edition could not be loaded (${esc(e.message)}). Run <code>python -m newsletter.build_edition</code> and open the site through <code>python -m newsletter.server</code>.</p></div>`;
    return;
  }
  state.particles = new Particles($('#fx'));
  setupMotion();
  render();
  if (PREVIEW) {
    addEventListener('message', (ev) => {
      if (ev.origin !== location.origin || !ev.data) return;
      if (ev.data.type === 'gmny-ping') { parent.postMessage({ type: 'gmny-ready' }, location.origin); return; }
      if (ev.data.type !== 'gmny-preview') return;
      state.config = ev.data.config || {};
      state.previewDate = ev.data.date || null;
      state.previewTheme = ev.data.themeId || null;
      render(true);
    });
    parent.postMessage({ type: 'gmny-ready' }, location.origin);
  }
}

// ---- motion -------------------------------------------------------------------------------------
function motionAllowed() {
  const saved = localStorage.getItem('gmny_motion');
  if (state.config.effects && state.config.effects.animations === false) return false;
  if (saved) return saved === 'on';
  return !matchMedia('(prefers-reduced-motion: reduce)').matches;
}
function setupMotion() {
  document.addEventListener('click', (ev) => {
    if (!ev.target.closest('#motion')) return;
    localStorage.setItem('gmny_motion', motionAllowed() ? 'off' : 'on');
    applyMotion();
  });
}
function applyMotion() {
  const on = motionAllowed();
  document.documentElement.classList.toggle('motion-off', !on);
  $('#motion').setAttribute('aria-pressed', String(!on));
  $('#motion').textContent = on ? '✨ Animations on' : '⏸ Animations off';
  state.particles.set(on ? state.deco.particles : [], (state.config.effects || {}).density ?? 1);
}

// ---- render -------------------------------------------------------------------------------------
function render(isPreview = false) {
  const now = new Date();
  const resolved = resolveTheme(state.content, state.config, now, { date: state.previewDate, themeId: state.previewTheme });
  state.resolved = resolved;
  state.date = resolved.date;
  applyTheme(resolved, state.config);
  state.deco = decorations(resolved, state.config);
  $('#characters').innerHTML = state.deco.characters.join('');
  const tags = [...new Set([...(resolved.main ? resolved.main.tags : []), ...resolved.others.flatMap((o) => o.tags || []), ...(resolved.season ? resolved.season.tags : []), ...themeTags(resolved.themeId)])];
  state.tags = tags;
  const e = state.edition;
  const T = resolved.theme;
  $('#app').innerHTML = `
    ${masthead(resolved)}
    <div class="wrap">${hero(resolved)}${celebrate(resolved, now)}${intro(resolved)}</div>
    <nav class="sections" aria-label="Sections"><ul>${[['headlines', 'Headlines'], ['mood', "City's Mood"], ['satisfaction', 'Satisfaction'], ['games', 'Games'], ['neighborhood', 'Neighborhood'], ['discover', 'Discover'], ['thought', 'Thought'], ['weekly', 'Weekly'], ['nyc-uae', 'NYC × UAE']].map(([id, l]) => `<li><a href="#${id}">${l}</a></li>`).join('')}</ul></nav>
    <main class="wrap">
      ${isUAE(resolved) ? uaeSection(true) : ''}
      ${headlines(e)}${mood(e)}${satisfaction(e)}${gamesShell()}${neighborhood(e)}${discover(resolved)}${thought(e)}${weekly(e)}
      ${isUAE(resolved) ? '' : uaeSection(false)}
    </main>
    ${footer(e, resolved)}`;
  // Games
  const words = state.content.words;
  const puzzle = generateCrossword(words, `xw-${state.date}`, tags);
  renderCrossword($('#g-crossword'), puzzle, state.date);
  const uaeTrivia = state.content.uae.trivia;
  const bank = isUAE(resolved) ? [...state.content.trivia, ...uaeTrivia] : state.content.trivia;
  renderQuiz($('#g-trivia'), pickTrivia(bank, state.date, tags), state.date, 'trivia');
  renderMystery($('#g-mystery'), e.mysteries, state.date, monthLong);
  renderGuessBorough($('#g-borough'), e.borough_clues, state.date, monthLong);
  renderProgress($('#g-progress'), state.date);
  const uaeQuiz = $('#uae-quiz');
  if (uaeQuiz) renderQuiz(uaeQuiz, pickTrivia(uaeTrivia, state.date, ['uae'], 4), state.date, 'uae-trivia');
  wireTabs(); wireDiscovery(); wireName(); wireTooltips(); wireNav();
  $('#hood-map')?.addEventListener('click', () => progress.record(state.date, 'explorer', true));
  document.querySelectorAll('.hood a[target]').forEach((a) => a.addEventListener('click', () => progress.record(state.date, 'explorer', true)));
  applyMotion();
  document.title = `Good Morning, New York! · ${T.name === 'Classic Edition' ? formatLong(state.date) : T.name}`;
  if (!isPreview) { /* keep scroll */ }
}

const isUAE = (r) => r.theme.group === 'UAE' || r.themeId === 'nyc-uae' || (state.config.nyc_uae_edition === 'on');
function themeTags(id) {
  const map = { christmas: ['christmas', 'winter'], halloween: ['halloween'], valentine: ['valentine'], newyear: ['newyear'], thanksgiving: ['thanksgiving'], easter: ['easter'], pizza: ['pizza'], coffee: ['coffee'], book: ['book'], movie: ['movies'], pet: ['pet'], earth: ['earth', 'environment'], women: ['women'], music: ['music'], food: ['food'], marathon: ['marathon'], ramadan: ['ramadan', 'uae'], eid: ['eid', 'uae'], 'nyc-uae': ['uae'] };
  return map[id] || (id.startsWith('uae') ? ['uae'] : [id]);
}

// ---- masthead, hero, banner, intro ---------------------------------------------------------------
function masthead(r) {
  const t = r.theme;
  const dubai = new Date().toLocaleString('en-US', { timeZone: DUBAI, hour: '2-digit', minute: '2-digit', weekday: 'short' });
  const ny = new Date().toLocaleString('en-US', { timeZone: NY, hour: '2-digit', minute: '2-digit', weekday: 'short' });
  return `<div class="topbar"><div class="wrap"><span class="edition-tag">${esc(t.name)}${state.previewDate || state.previewTheme ? ' · <span class="sample">Preview</span>' : ''}</span>
      <span>New York ${ny} · Dubai ${dubai}</span><span class="tools"><button id="motion" class="chip" aria-pressed="false">✨ Animations on</button><a class="chip" href="studio.html" title="Theme Studio (editors)">🎨 Studio</a></span></div></div>
    <header class="masthead wrap"><div class="kicker">Your daily city newsletter</div>
      <h1>Good Morning<span class="comma">,</span> New York!</h1>
      <p class="tagline">Your city. Your stories. Your morning.</p>
      ${t.arabic ? `<p class="arabic" lang="ar">${esc(t.arabic)}<small>${esc(t.arabicNote || '')}</small></p>` : ''}
      <div class="dateline"><span>${esc(formatLong(state.date))}</span><span>Edition based on CitySignal data to ${esc(state.edition.meta.data_through_label)}</span><span>Vol. ${new Date(state.date).getUTCFullYear() - 2025} · No. ${dayOfYear(state.date)}</span></div></header>
    ${state.deco.garland}`;
}
function dayOfYear(iso) { return Math.round((Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) - Date.UTC(+iso.slice(0, 4), 0, 0)) / 86400000); }
function greetingWord() {
  const h = new Date().getHours();
  return h < 5 ? 'Up early' : h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
}
function hero(r) {
  const name = localStorage.getItem('gmny_name');
  const main = r.main;
  const sub = main ? main.banner : r.theme.banner ? r.theme.banner : r.season ? `${/^[aeiou]/.test(r.season.theme) ? 'An' : 'A'} ${r.season.theme} ${new Date(state.date).toLocaleDateString('en-US', { weekday: 'long', timeZone: 'UTC' })} in the five boroughs.` : 'Here is what is happening in your city.';
  return `<div class="hero">${skyline(r.theme.hero)}<div class="hero-text"><p class="greeting">${greetingWord()}, ${name ? esc(name) : 'New York'}!</p>
    <p class="sub">${esc(sub)} <button class="name-btn" id="name-btn">${name ? 'Not you?' : 'Add your name'}</button></p></div></div>`;
}
function celebrate(r, now) {
  const all = r.main ? [r.main, ...r.others] : r.others;
  const upcoming = upcomingOccasions(state.content.occasions, now, state.config, 21, state.previewDate).filter((o) => !all.some((a) => a.id === o.id)).slice(0, 4);
  const banner = r.theme.banner || (r.main && r.main.banner);
  const head = all.length || banner ? `<div class="celebrate" role="status"><span class="badge">Today we're celebrating</span><div><p>${esc(r.main ? r.main.name : r.theme.name)}${r.main && !r.main.isMainDay ? (r.main.daysToMain > 0 ? ` · ${r.main.daysToMain} day${r.main.daysToMain > 1 ? 's' : ''} to go` : ' · the celebration continues') : ''}</p>
      ${banner && r.main ? '' : banner ? `<p class="also">${esc(banner)}</p>` : ''}
      ${r.others.length ? `<p class="also">Also today: ${r.others.map((o) => esc(o.name)).join(' · ')}</p>` : ''}</div></div>`
    : `<div class="celebrate"><span class="badge">Today we're celebrating</span><p>${r.season ? `${cap(r.season.theme)} in New York` : 'An ordinary, wonderful day in New York'}</p></div>`;
  return head + (upcoming.length ? `<div class="upcoming">${upcoming.map((o) => `<span>📅 ${esc(o.name)} in ${o.days} day${o.days > 1 ? 's' : ''}${o.tz === DUBAI ? ' (UAE)' : ''}</span>`).join('')}</div>` : '');
}
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
function intro(r) {
  const e = state.edition, h = e.headlines, c = h.categories[0];
  const flavor = { christmas: 'The lights are up and the rink is busy.', halloween: 'Costumes are ready and the jack-o\'-lanterns are glowing.', thanksgiving: 'Thanksgiving week is here: the balloons are getting ready and so are the kitchens.', valentine: 'Love is in the air, and on every flower cart.', ramadan: 'Wishing a peaceful Ramadan to everyone observing, from Queens to Abu Dhabi.', eid: 'Eid Mubarak to every family celebrating today.', 'uae-national': 'Today we celebrate the UAE and the friendship between two great cities.', autumn: 'The leaves are turning in Central Park.', winter: 'Bundle up: it is a winter morning in the city.', spring: 'The blossoms are out and the parks are waking up.', summer: 'Sunscreen on: it is summer in the city.' }[r.themeId] || 'Pour a coffee and settle in.';
  return `<div class="intro"><p>${esc(flavor)} In this edition: what New Yorkers told 311, how happy they were with the answers, a fresh crossword, and a neighborhood worth a weekend trip. The big story in the data: ${esc(c.label)} made up ${num(c.share_pct, 1)}% of the ${num(h.total)} requests in ${esc(h.period_label)}, and ${esc(h.rising[0] ? `${h.rising[0].label} requests in ${areaThe(h.rising[0].area_label)} rose ${signed(h.rising[0].change_pct)} on a year earlier` : 'the city kept busy')}.</p></div>
    <p class="freshness"><b>About the data:</b> ${esc(e.meta.freshness)} ${esc(e.meta.scope_note)}</p>`;
}
const areaThe = (l) => (l === 'Bronx' ? 'the Bronx' : l);

// ---- headlines ----------------------------------------------------------------------------------
// Red/green follows meaning, not direction: more requests = red, more satisfaction = green.
function deltaChip(p, { higherIsGood = false, unit = '%' } = {}) {
  if (p === null || p === undefined) return '';
  const bad = higherIsGood ? p < 0 : p > 0;
  const cls = Math.abs(p) < 1 ? 'flat' : bad ? 'up' : 'down';
  return `<span class="delta ${cls}">${p > 0 ? '▲' : p < 0 ? '▼' : '■'} ${signed(p, 1, unit)}</span>`;
}
function headlines(e) {
  const h = e.headlines, a = e.recent_activity, u = e.unusual;
  return `<section id="headlines" class="block"><div class="section-head"><span class="eyebrow">The Morning Headlines · NYC 311</span><h2>What's happening in New York?</h2></div>
    <div class="grid g2">
      <div class="card feature"><h3>What residents reported</h3><div class="explainer">${e.narrative.lines.map((l) => `<p>${esc(l)}</p>`).join('')}</div>
        <p class="ai-note">✍️ ${esc(e.narrative.method)}</p></div>
      <div class="card"><span class="period hist">${esc(h.period_label)} · latest complete month</span>
        <p class="big-number">${num(h.total)}<small>requests across the five core services · ${deltaChip(h.total_change_vs_year_earlier_pct)} vs ${esc(monthLong(h.year_earlier))}</small></p>
        <h4 style="margin-top:16px">Top reported categories</h4>
        ${hbars(h.categories.map((c) => ({ label: c.label, value: c.requests, slot: c.slot, note: `${num(c.share_pct, 1)}% · ${signed(c.change_vs_year_earlier_pct)} y/y` })), { caption: `Requests by service, ${h.period_label}`, valueLabel: 'Requests', extra: { header: 'Change vs a year earlier', value: (i) => i.note.split('· ')[1] } })}
        <p class="source">${esc(h.scope_note)}</p></div>
    </div>
    <div class="grid g3" style="margin-top:18px">
      <div class="card"><h4>Most requests by borough</h4>${hbars(h.boroughs.map((b) => ({ label: b.label, value: b.requests, color: 'var(--accent-2)', note: `${num(b.share_pct, 1)}% · led by ${b.top_service}` })), { caption: `Requests by borough, ${h.period_label}`, valueLabel: 'Requests' })}
        <p class="source">${esc(h.per_resident_note)}</p></div>
      <div class="card"><h4>Biggest increases</h4><ul class="movers">${h.rising.map((m) => `<li><span>${esc(m.label)} · ${esc(areaThe(m.area_label))}</span><span>${deltaChip(m.change_pct)}</span></li>`).join('')}</ul>
        <h4 style="margin-top:16px">Biggest decreases</h4><ul class="movers">${h.falling.map((m) => `<li><span>${esc(m.label)} · ${esc(areaThe(m.area_label))}</span><span>${deltaChip(m.change_pct)}</span></li>`).join('')}</ul>
        <p class="source">${esc(h.mover_rule)}</p></div>
      <div class="card tint"><h4>Interesting & unusual</h4><ul class="unusual">${u.items.map((i) => `<li>${esc(i.text)}${i.data_to ? `<span class="when">Early-warning scan · data to ${esc(i.data_to)}</span>` : ''}</li>`).join('') || '<li>No unusual signals in the latest scan.</li>'}</ul><p class="source">${esc(u.note)}</p></div>
    </div>
    ${a.available ? `<div class="card" style="margin-top:18px"><div class="section-head" style="margin:0"><h3 style="margin:0">Latest trends: the request-level snapshot</h3><span class="period live">${esc(a.start)} → ${esc(a.end)}</span></div>
      <p class="lede" style="font-size:16px">The most recent individual requests in the data. ${a.busiest_full_day ? `Busiest full day: ${esc(a.busiest_full_day.day)} (${num(a.busiest_full_day.requests)} requests).` : ''} ${a.busiest_hour !== null ? `New requests peak around ${String(a.busiest_hour).padStart(2, '0')}:00.` : ''}</p>
      <div class="grid g2"><div>${dailyColumns(a.daily, { caption: 'Requests per day in the request-level snapshot' })}</div>
      <div><h4>Most common details</h4>${hbars(a.top_descriptors.map((d) => ({ label: `${d.descriptor}`, value: d.requests, color: 'var(--accent)', note: d.service })), { caption: 'Most common request details in the snapshot', valueLabel: 'Requests' })}</div></div>
      <p class="source">${esc(a.note)}</p></div>` : ''}
  </section>`;
}

// ---- mood -----------------------------------------------------------------------------------------
function mood(e) {
  const m = e.mood, h = e.headlines;
  const pos = Math.max(2, Math.min(98, 50 + (m.change_vs_year_earlier_pct || 0) * 2));
  const months = m.months;
  const serviceSeries = h.categories.map((c) => ({ name: c.label, slot: c.slot, values: m.service_series[c.service] }));
  const labels = Object.fromEntries(h.categories.map((c) => [c.service, c.label]));
  const faces = { busy: '😤 Busy and vocal', up: '🙂 A little busier', calm: '😌 Steady', down: '😴 Calmer than usual' };
  return `<section id="mood" class="block"><div class="section-head"><span class="eyebrow">The City's Mood</span><h2>How is New York feeling?</h2></div>
    <div class="grid g3">
      <div class="card feature"><h4>Mood check · ${esc(m.period_label)}</h4><p class="mood-face">${esc(faces[m.mood_key] || m.mood)}</p>
        <div class="mood-meter" data-tip="${esc(`${signed(m.change_vs_year_earlier_pct)} vs the same month last year`)}"><i style="left:${pos}%"></i><span style="left:0">calmer</span><span style="right:0">busier</span></div>
        <p style="font:500 15px/1.5 var(--sans)">${num(h.total)} requests, ${signed(m.change_vs_year_earlier_pct)} on a year earlier. Busiest month in the last two years: <b>${esc(monthLong(m.busiest_month))}</b>; quietest: <b>${esc(monthLong(m.quietest_month))}</b>.</p>
        <p class="source">${esc(m.mood_rule)}</p></div>
      <div class="card span2"><h4>What New Yorkers asked for · ${esc(m.period_label)}</h4>${segmented(h.categories.map((c) => ({ label: c.label, value: c.requests, slot: c.slot })), { caption: `Share of requests by service, ${m.period_label}` })}
        <h4 style="margin-top:18px">Neighborhood comparison: borough × service</h4>${matrix(m.matrix, h.categories.map((c) => c.service), labels, { caption: `Requests by borough and service, ${m.period_label}` })}
        <p class="source">Darker = more requests. ${esc(h.per_resident_note)}</p></div>
    </div>
    <div class="grid g2" style="margin-top:18px">
      <div class="card"><h4>Two years of requests, citywide</h4>${lineChart([{ name: 'All five services', color: 'var(--accent)', values: m.total_series }], months, { caption: 'Requests per month, all five services', yFmt: (v) => num(v / 1000, 0) + 'k' })}
        <p class="source">Complete months ${esc(monthLong(months[0]))} to ${esc(monthLong(months[months.length - 1]))}. Requests rise every winter, driven by heat complaints and parking.</p></div>
      <div class="card"><h4>By service · each on its own scale</h4><div class="multiples">${serviceSeries.map((sv) => {
        const vals = months.map((mm) => sv.values[mm] || 0), last = vals[vals.length - 1];
        const peak = months[vals.indexOf(Math.max(...vals))];
        return `<div class="multiple" data-tip="${esc(`${sv.name}: ${num(last)} in ${monthLong(months[months.length - 1])}; peak ${monthLong(peak)}`)}"><span class="m-name"><i style="background:${SLOTS[sv.slot]}"></i>${esc(sv.name)}</span>${sparkline(vals, { w: 220, h: 44, color: SLOTS[sv.slot] })}<span class="m-val">${num(last)}<small>peak ${esc(monthLong(peak).replace(/ (\d{2})(\d{2})$/, ' $2'))}</small></span></div>`;
      }).join('')}</div>
        ${lineChart(serviceSeries, months, { caption: 'Requests per month by service', yFmt: (v) => num(v) }).replace(/^<figure class="chart"><svg[\s\S]*?<\/svg>(<ul class="legend">[\s\S]*?<\/ul>)?/, '<figure class="chart">')}
        <p class="source">Shapes, not sizes: each line has its own scale so smaller services stay visible. Heat/Hot Water peaks every winter.</p></div>
    </div>
    ${m.resolution.length ? `<div class="card tint" style="margin-top:18px"><h4>How fast are requests resolved? · requests opened in ${esc(monthLong(m.resolution_period))}</h4>
      ${hbars(m.resolution.map((r) => ({ label: r.label, value: r.avg_hours, slot: h.categories.find((c) => c.service === r.service).slot, note: r.year_earlier_hours ? `a year earlier: ${num(r.year_earlier_hours, 1)} h` : '' })), { unit: ' h', digits: 1, caption: `Average resolution hours, ${monthLong(m.resolution_period)}`, valueLabel: 'Average hours' })}
      <p class="source">${esc(m.resolution_note)}</p></div>` : ''}
  </section>`;
}

// ---- satisfaction ---------------------------------------------------------------------------------
function satisfaction(e) {
  const s = e.satisfaction, cc = s.call_centre;
  const good = s.by_service.slice(0, 2), bad = s.by_service.slice(-2).reverse();
  const months = Object.keys(s.monthly).slice(-24);
  const lastCC = cc.available ? cc.years[cc.years.length - 1] : null, prevCC = cc.available ? cc.years[cc.years.length - 2] : null;
  return `<section id="satisfaction" class="block"><div class="section-head"><span class="eyebrow">NYC Satisfaction Corner</span><h2>Were New Yorkers happy with the answer?</h2></div>
    <p class="lede">${esc(s.label)}</p>
    <div class="grid g3">
      <div class="card feature"><span class="period hist">${esc(s.window_label)}</span>
        <p class="big-number">${num(s.current.rate, 1)}%<small>of ${num(s.current.responses)} survey responses were satisfied · ${deltaChip(s.change_points, { higherIsGood: true, unit: ' pts' })} vs ${esc(s.comparison_label)} (${num(s.year_earlier.rate, 1)}%)</small></p>
        <div class="good-bad" style="margin-top:14px"><div class="good"><b>😊 Doing well</b><ul>${good.map((x) => `<li>${esc(x.label)}: ${num(x.rate, 1)}%</li>`).join('')}</ul></div><div class="bad"><b>🛠 Needs improvement</b><ul>${bad.map((x) => `<li>${esc(x.label)}: ${num(x.rate, 1)}%</li>`).join('')}</ul></div></div>
        ${s.excluded_note ? `<p class="source">${esc(s.excluded_note)}</p>` : ''}</div>
      <div class="card"><h4>Satisfied, by service</h4>${hbars(s.by_service.map((x) => ({ label: x.label, value: x.rate, slot: x.slot, note: x.year_earlier_rate !== null ? `a year earlier ${num(x.year_earlier_rate, 1)}%` : '' })), { unit: '%', digits: 1, max: 100, caption: `Share satisfied by service, ${s.window_label}`, valueLabel: 'Satisfied' })}
        <h4 style="margin-top:16px">By borough</h4>${hbars(s.by_area.map((x) => ({ label: x.label, value: x.rate, color: 'var(--accent-2)', note: `${num(x.responses)} responses` })), { unit: '%', digits: 1, max: 100, caption: `Share satisfied by borough, ${s.window_label}`, valueLabel: 'Satisfied' })}
        <p class="source">${esc(s.min_responses_rule)}</p></div>
      <div class="card tint"><h4>In plain language</h4><ul style="padding-left:18px;margin:0;font:500 15px/1.5 var(--sans)">${s.findings.map((f) => `<li style="margin-bottom:8px">${esc(f)}</li>`).join('')}</ul></div>
    </div>
    <div class="grid g2" style="margin-top:18px">
      <div class="card"><h4>Monthly satisfaction rate</h4>${lineChart([{ name: 'Satisfied', color: 'var(--accent-2)', values: s.monthly }], months, { caption: 'Share of survey responses satisfied, by month', yFmt: (v) => num(v, 0) + '%', yMin: 0 })}
        <div class="stat-row" style="margin-top:10px">${s.yearly.map((y) => `<div class="stat"><b>${num(y.rate, 1)}%</b><span>${y.year} (${monthLong(y.first).split(' ')[0].slice(0, 3)}–${monthLong(y.last).split(' ')[0].slice(0, 3)}) · ${num(y.responses)} responses</span></div>`).join('')}</div></div>
      ${cc.available ? `<div class="card"><h4>311 call-centre experience</h4><p style="font:500 14px/1.5 var(--sans);margin:0 0 10px">${esc(cc.label)}</p>
        <div class="stat-row"><div class="stat"><b>${num(lastCC.avg_overall, 2)}/5</b><span>overall satisfaction, ${lastCC.year} ${prevCC ? `(${prevCC.year}: ${num(prevCC.avg_overall, 2)})` : ''}</span></div>
        <div class="stat"><b>${num(lastCC.avg_agent_service, 2)}/5</b><span>agent customer service, ${lastCC.year}</span></div><div class="stat"><b>${num(lastCC.nps, 0)}</b><span>Net Promoter Score, ${lastCC.year} ${prevCC ? `(${prevCC.year}: ${num(prevCC.nps, 0)})` : ''}</span></div></div>
        ${hbars(cc.years.map((y) => ({ label: y.year, value: y.avg_overall, color: 'var(--accent)', note: `${num(y.responses)} responses` })), { digits: 2, max: 5, caption: 'Average overall call-centre satisfaction by year (1-5)', valueLabel: 'Average score' })}
        <p class="source">${esc(cc.note)} Data ${esc(monthLong(cc.first_month))} to ${esc(monthLong(cc.last_month))}.</p></div>` : ''}
    </div></section>`;
}

// ---- games shell ----------------------------------------------------------------------------------
function gamesShell() {
  const tabs = [['crossword', '🧩 Crossword'], ['trivia', '🗽 NYC Trivia'], ['mystery', '🕵️ 311 Mystery'], ['borough', '📍 Guess the Borough'], ['progress', '🏆 Daily Challenge']];
  return `<section id="games" class="block"><div class="section-head"><span class="eyebrow">Daily Games</span><h2>Play today's puzzles</h2></div>
    <p class="lede">A new crossword, trivia set, 311 mystery and borough puzzle every day. Same puzzles for everyone, so compare scores with friends.</p>
    <div class="games-tabs" role="tablist">${tabs.map(([id, l], i) => `<button role="tab" aria-selected="${i === 0}" aria-controls="g-${id}" data-tab="${id}">${l}</button>`).join('')}</div>
    <div class="card">${tabs.map(([id], i) => `<div class="game-panel" id="g-${id}" role="tabpanel" ${i ? 'hidden' : ''}></div>`).join('')}</div></section>`;
}
function wireTabs() {
  document.querySelectorAll('.games-tabs button').forEach((b) => b.addEventListener('click', () => {
    document.querySelectorAll('.games-tabs button').forEach((x) => x.setAttribute('aria-selected', String(x === b)));
    document.querySelectorAll('.game-panel').forEach((p) => { p.hidden = p.id !== `g-${b.dataset.tab}`; });
  }));
}

// ---- neighborhood ---------------------------------------------------------------------------------
function neighborhood(e) {
  const hoods = state.content.hoods;
  const idx = Math.floor(seededRandom(`hood-${state.date}`)() * hoods.length);
  const n = hoods[idx], s = e.neighborhood_stats[n.id] || { requests: 0 };
  const borough = { BRONX: 'The Bronx', BROOKLYN: 'Brooklyn', MANHATTAN: 'Manhattan', QUEENS: 'Queens', 'STATEN ISLAND': 'Staten Island' }[n.borough];
  const c = s.center, d = 0.018;
  const map = c ? `<iframe id="hood-map" class="map" title="Map of ${esc(n.name)}" loading="lazy" src="https://www.openstreetmap.org/export/embed.html?bbox=${c.lon - d},${c.lat - d * 0.75},${c.lon + d},${c.lat + d * 0.75}&layer=mapnik&marker=${c.lat},${c.lon}"></iframe>
    <p class="note"><a target="_blank" rel="noopener" href="https://www.openstreetmap.org/?mlat=${c.lat}&mlon=${c.lon}#map=15/${c.lat}/${c.lon}">Open the map ↗</a> · ${esc(s.center_note)} Map © OpenStreetMap contributors.</p>` : '';
  const top = s.by_service && s.by_service[0];
  return `<section id="neighborhood" class="block"><div class="section-head"><span class="eyebrow">Neighborhood of the Day</span><h2>Say hello to ${esc(n.name)}</h2></div>
    <div class="hood"><div class="card feature"><span class="period">${esc(borough)} · ZIP ${esc(n.zips.join(', '))}</span><h3>${esc(n.name)}</h3><p class="tagline">${esc(n.tagline)}</p>
      <h4>Did you know?</h4><ul class="facts">${n.facts.map((f) => `<li>${esc(f)}</li>`).join('')}</ul>
      <h4>Famous attractions</h4><ul class="pill-list">${n.attractions.map((a) => `<li><a target="_blank" rel="noopener" href="https://www.openstreetmap.org/search?query=${encodeURIComponent(`${a}, ${n.name}, New York`)}">${esc(a)}</a></li>`).join('')}</ul>
      <h4>Food & local culture</h4><p style="margin:0 0 6px">${esc(n.food)}</p><p style="margin:0 0 12px;color:var(--ink-2)">${esc(n.culture)}</p>
      <h4>Places to explore</h4><ul class="facts">${n.explore.map((f) => `<li>${esc(f)}</li>`).join('')}</ul></div>
    <div><div class="card">${map}</div>
      <div class="card" style="margin-top:14px"><h4>Recent 311 activity · <span class="period live">${esc(s.window || '')}</span></h4>
        ${s.requests ? `<p style="font:500 15px/1.5 var(--sans);margin:0 0 10px"><b>${num(s.requests)}</b> requests from these ZIP codes (${num(s.share_of_borough_pct, 1)}% of ${esc(borough)}'s in the snapshot). Most common: <b>${esc(top.label)}</b>. ${num(s.closed_pct, 0)}% were already closed when extracted.</p>
          ${hbars(s.by_service.map((x) => ({ label: x.label, value: x.requests, slot: x.slot })), { caption: `${n.name}: requests by service in the snapshot`, valueLabel: 'Requests' })}
          <h4 style="margin-top:14px">What residents reported</h4><ul class="pill-list">${s.top_descriptors.map((x) => `<li>${esc(x.descriptor.toLowerCase())} · ${num(x.requests)}</li>`).join('')}</ul>
          <p class="source">Request-level snapshot; neighborhood ≈ the ZIP codes listed (ZIPs do not match neighborhood borders exactly). ${s.possible_repeat_locations ? `${num(s.possible_repeat_locations)} locations had possible repeat reports (same issue, same spot, same day; not confirmed duplicates).` : ''}</p>`
        : '<p class="note">No requests from these ZIP codes in the current snapshot.</p>'}</div></div></div></section>`;
}

// ---- discover ---------------------------------------------------------------------------------------
function discover(r) {
  const season = [r.themeId, r.season && r.season.theme].filter(Boolean);
  const items = [...state.content.discovery].sort((a, b) => ((b.season || []).some((x) => season.includes(x)) ? 1 : 0) - ((a.season || []).some((x) => season.includes(x)) ? 1 : 0));
  const cats = ['All', ...new Set(items.map((i) => i.cat))];
  return `<section id="discover" class="block"><div class="section-head"><span class="eyebrow">NYC Bucket List & Discovery</span><h2>Things to eat, see and do</h2></div>
    <div class="filters" role="group" aria-label="Filter">${cats.map((c, i) => `<button class="chip" aria-pressed="${i === 0}" data-cat="${esc(c)}">${esc(c)}</button>`).join('')}</div>
    <div class="grid g3" id="disc-grid">${items.map((i) => `<article class="disc-card" data-cat="${esc(i.cat)}"><div class="pic">${i.photo ? `<img src="${esc(i.photo)}" alt="${esc(i.title)}" loading="lazy">` : discoveryArt(i.art)}</div>
      <div class="body"><span class="cat">${esc(i.cat)}${(i.season || []).some((x) => season.includes(x)) ? '<span class="seasonal">In season</span>' : ''}</span><h3>${esc(i.title)}</h3><p>${esc(i.blurb)}</p>
      <span class="where">📍 ${esc(i.where)} · <a target="_blank" rel="noopener" href="https://www.openstreetmap.org/search?query=${encodeURIComponent(i.map + ', New York')}">map ↗</a></span></div></article>`).join('')}</div>
    <p class="source">Editor's picks. Check opening hours before you go. Illustrations are original; editors can add photographs in Theme Studio.</p></section>`;
}
function wireDiscovery() {
  document.querySelectorAll('.filters .chip').forEach((b) => b.addEventListener('click', () => {
    document.querySelectorAll('.filters .chip').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    document.querySelectorAll('.disc-card').forEach((c) => { c.hidden = b.dataset.cat !== 'All' && c.dataset.cat !== b.dataset.cat; });
  }));
}

// ---- thought, weekly, uae -------------------------------------------------------------------------
function thought(e) {
  const rand = seededRandom(`thought-${state.date}`);
  const t = state.content.thoughts[Math.floor(rand() * state.content.thoughts.length)];
  const fact = t.use_data ? e.data_facts[Math.floor(rand() * e.data_facts.length)] : null;
  return `<section id="thought" class="block"><div class="thought"><span class="eyebrow">A Thought for the City</span><blockquote>${esc(t.text)}</blockquote>
    ${fact ? `<p class="data-tie">📊 From today's data: ${esc(fact)}</p>` : ''}<p class="note">An original thought from the Good Morning, New York! desk.</p></div></section>`;
}
function weekly(e) {
  const w = e.weekly;
  return `<section id="weekly" class="block"><div class="section-head"><span class="eyebrow">Weekly NYC Wrap-Up</span><h2>The week in New York</h2></div>
    <div class="grid g2 weekly"><div class="card feature"><span class="period">Week ending ${esc(w.week_ending)}</span><p style="font:600 15px/1.5 var(--sans)">${esc(w.data_status)}</p>
      <h4>Biggest 311 trends</h4><ul>${w.trends.map((x) => `<li>${esc(x)}</li>`).join('')}</ul><h4 style="margin-top:12px">Important changes</h4><ul>${w.changes.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>
    <div class="card"><h4>Neighborhood highlight</h4><p>${esc(w.neighborhood || '')}</p><h4>Satisfaction update</h4><p>${esc(w.satisfaction)}</p>
      <h4>Interesting discovery</h4><p>${esc(e.data_facts[2] || e.data_facts[0])}</p>
      <h4>😮 The week's most surprising finding</h4><p style="font:700 18px/1.45 var(--serif)">${esc(w.surprising || '')}</p><p class="source">${esc(w.note)}</p></div></div></section>`;
}
function uaeSection(featured) {
  const u = state.content.uae;
  return `<section id="nyc-uae" class="block"><div class="section-head"><span class="eyebrow">Special Edition</span><h2>NYC Meets UAE 🇺🇸 × 🇦🇪</h2></div>
    <p class="lede">${esc(u.intro)}${featured ? '' : ' (Featured on UAE celebration days; always here for curious readers.)'}</p>
    <div class="grid g2"><div class="card"><div class="uae-compare"><div class="uae-row head"><b></b><div>🗽 New York</div><div>🇦🇪 UAE</div></div>
      ${u.comparisons.map((c) => `<div class="uae-row"><b>${esc(c.topic)}</b><div class="nyc">${esc(c.nyc)}</div><div class="uae">${esc(c.uae)}</div></div>`).join('')}</div></div>
    <div class="card tint"><h4>NYC vs UAE quiz</h4><div id="uae-quiz"></div></div></div></section>`;
}
function footer(e, r) {
  return `<footer><div class="wrap cols"><div><b>Good Morning, New York!</b><br>Your city. Your stories. Your morning.<br>Built on CitySignal · NYC 311 open data.</div>
    <div><b>Today's edition</b><br>Theme: ${esc(r.theme.name)}<br>${esc(r.reason)}<br>Generated ${esc(e.meta.generated_at_utc.replace('T', ' ').slice(0, 16))} UTC</div>
    <div><b>Data sources</b><br>${esc(e.meta.source_label || '')}<br>${Object.values(e.meta.sources).map((s) => `<code style="font-size:11px">${esc(s)}</code>`).join('<br>')}</div></div></footer>`;
}

// ---- small interactions ---------------------------------------------------------------------------
function wireName() {
  $('#name-btn')?.addEventListener('click', () => {
    const box = document.createElement('form');
    box.innerHTML = '<input aria-label="Your first name" placeholder="Your first name" maxlength="24" style="font:inherit;padding:4px 8px;border-radius:6px;border:0"> <button class="chip">Save</button>';
    $('#name-btn').replaceWith(box);
    box.querySelector('input').value = localStorage.getItem('gmny_name') || '';
    box.querySelector('input').focus();
    box.addEventListener('submit', (ev) => { ev.preventDefault(); const v = box.querySelector('input').value.trim(); if (v) localStorage.setItem('gmny_name', v); else localStorage.removeItem('gmny_name'); render(); });
  });
}
function wireTooltips() {
  const tip = $('#tip');
  document.addEventListener('pointermove', (ev) => {
    const t = ev.target.closest && ev.target.closest('[data-tip]');
    document.querySelectorAll('.crosshair').forEach((c) => (c.style.opacity = 0));
    if (!t) { tip.classList.remove('on'); return; }
    tip.textContent = t.dataset.tip; tip.classList.add('on');
    const x = Math.min(innerWidth - tip.offsetWidth - 10, ev.clientX + 14), y = Math.min(innerHeight - tip.offsetHeight - 10, ev.clientY + 14);
    tip.style.left = `${x}px`; tip.style.top = `${y}px`;
    if (t.dataset.x) { const ch = t.closest('svg').querySelector('.crosshair'); ch.setAttribute('x1', t.dataset.x); ch.setAttribute('x2', t.dataset.x); ch.style.opacity = 1; }
  }, { passive: true });
}
function wireNav() {
  const links = [...document.querySelectorAll('nav.sections a')];
  const obs = new IntersectionObserver((entries) => entries.forEach((en) => { if (en.isIntersecting) links.forEach((a) => a.classList.toggle('active', a.hash === `#${en.target.id}`)); }), { rootMargin: '-40% 0px -55% 0px' });
  document.querySelectorAll('section.block[id]').forEach((s) => obs.observe(s));
}

boot();
