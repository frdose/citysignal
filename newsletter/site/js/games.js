// Daily games. Everything is seeded by the edition date so every reader gets the same puzzle each day.
// Scores and progress are stored only in this browser (localStorage) and only if the reader keeps tracking on.
import { seededRandom, shuffle, addDays, daysBetween } from './calendar.js';
import { esc, num, hbars } from './charts.js';

// ---------------------------------------------------------------------------------------------- progress
const KEY = 'gmny_progress';
export const progress = {
  load() { try { return JSON.parse(localStorage.getItem(KEY)) || { enabled: true, days: {} }; } catch { return { enabled: true, days: {} }; } },
  save(p) { try { localStorage.setItem(KEY, JSON.stringify(p)); } catch { /* storage unavailable */ } },
  record(date, game, value) {
    const p = this.load();
    if (!p.enabled) return;
    p.days[date] = { ...(p.days[date] || {}), [game]: value };
    this.save(p);
    document.dispatchEvent(new CustomEvent('gmny:progress'));
  },
  day(date) { return this.load().days[date] || {}; },
  streak(today) {
    const p = this.load(); let n = 0;
    for (let d = today; p.days[d] && Object.keys(p.days[d]).length; d = addDays(d, -1)) n++;
    return n;
  },
  points() { return Object.values(this.load().days).reduce((s, d) => s + Object.values(d).reduce((a, v) => a + (typeof v === 'object' ? (v.points || 0) : 0), 0), 0); },
};

// ---------------------------------------------------------------------------------------------- crossword
export function generateCrossword(bank, seedText, tags = [], { size = 15, target = 11 } = {}) {
  const words = bank.filter((w) => w.w.length >= 3 && w.w.length <= size - 2);
  let best = null;
  for (let attempt = 0; attempt < 30; attempt++) {
    const rand = seededRandom(`${seedText}#${attempt}`);
    const themed = shuffle(words.filter((w) => w.t.some((t) => tags.includes(t))), rand).slice(0, 6);
    const rest = shuffle(words.filter((w) => !themed.includes(w)), rand);
    const order = [...themed, ...rest];
    const result = buildGrid(order, size, target, rand);
    const area = (result.maxR - result.minR + 1) * (result.maxC - result.minC + 1);
    const themedCount = result.placed.filter((p) => themed.includes(p.word)).length;
    const score = result.placed.length * 10 + result.crossings * 3 + themedCount * 6 - area / 12;
    if (!best || score > best.score) best = { ...result, score };
  }
  return finalize(best);
}

function buildGrid(order, size, target, rand) {
  const grid = new Map();
  const used = new Map(); // cell -> directions already running through it
  const at = (r, c) => grid.get(`${r},${c}`);
  const placed = [];
  let crossings = 0;
  const fits = (word, r, c, dir) => {
    const [dr, dc] = dir === 'across' ? [0, 1] : [1, 0];
    const endR = r + dr * (word.length - 1), endC = c + dc * (word.length - 1);
    if (r < 0 || c < 0 || endR >= size || endC >= size) return -1;
    if (at(r - dr, c - dc) || at(endR + dr, endC + dc)) return -1;
    let cross = 0;
    for (let i = 0; i < word.length; i++) {
      const rr = r + dr * i, cc = c + dc * i, cur = at(rr, cc);
      if (cur) { if (cur !== word[i] || (used.get(`${rr},${cc}`) || '').includes(dir)) return -1; cross++; continue; }
      if (at(rr + dc, cc + dr) || at(rr - dc, cc - dr)) return -1; // side neighbours must be empty
    }
    return cross === word.length ? -1 : cross;
  };
  const put = (entry, r, c, dir) => {
    const [dr, dc] = dir === 'across' ? [0, 1] : [1, 0];
    for (let i = 0; i < entry.w.length; i++) { const k = `${r + dr * i},${c + dc * i}`; grid.set(k, entry.w[i]); used.set(k, (used.get(k) || '') + dir); }
    placed.push({ word: entry, r, c, dir });
  };
  const first = order[0];
  put(first, Math.floor(size / 2), Math.floor((size - first.w.length) / 2), 'across');
  for (const entry of order.slice(1)) {
    if (placed.length >= target) break;
    if (placed.some((p) => p.word.w === entry.w)) continue;
    const options = [];
    for (const [key, letter] of grid) {
      const [r, c] = key.split(',').map(Number);
      for (let j = 0; j < entry.w.length; j++) {
        if (entry.w[j] !== letter) continue;
        for (const dir of ['across', 'down']) {
          const sr = dir === 'down' ? r - j : r, sc = dir === 'across' ? c - j : c;
          const cross = fits(entry.w, sr, sc, dir);
          if (cross > 0) options.push({ sr, sc, dir, cross, jitter: rand() });
        }
      }
    }
    if (!options.length) continue;
    options.sort((a, b) => (b.cross - a.cross) || (a.jitter - b.jitter));
    const o = options[0];
    put(entry, o.sr, o.sc, o.dir);
    crossings += o.cross;
  }
  let minR = size, minC = size, maxR = 0, maxC = 0;
  for (const key of grid.keys()) { const [r, c] = key.split(',').map(Number); minR = Math.min(minR, r); minC = Math.min(minC, c); maxR = Math.max(maxR, r); maxC = Math.max(maxC, c); }
  return { grid, placed, crossings, minR, minC, maxR, maxC };
}

function finalize(b) {
  const rows = b.maxR - b.minR + 1, cols = b.maxC - b.minC + 1;
  const cells = Array.from({ length: rows }, () => Array(cols).fill(null));
  for (const [key, letter] of b.grid) { const [r, c] = key.split(',').map(Number); cells[r - b.minR][c - b.minC] = { letter, num: null }; }
  const entries = b.placed.map((p) => ({ answer: p.word.w, clue: p.word.c, dir: p.dir, row: p.r - b.minR, col: p.c - b.minC }));
  const starts = [...new Set(entries.map((e) => `${e.row},${e.col}`))].map((k) => k.split(',').map(Number)).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  starts.forEach(([r, c], i) => { cells[r][c].num = i + 1; });
  for (const e of entries) e.num = cells[e.row][e.col].num;
  entries.sort((a, b) => a.num - b.num);
  return { rows, cols, cells, entries };
}

export function renderCrossword(el, puzzle, date) {
  const saveKey = `gmny_xw_${date}`;
  let state; try { state = JSON.parse(localStorage.getItem(saveKey)); } catch { state = null; }
  state = state || { letters: {}, hints: 0, checks: 0, done: false, start: Date.now(), revealed: false };
  const save = () => { try { localStorage.setItem(saveKey, JSON.stringify(state)); } catch { /* ignore */ } };
  let dir = 'across', cur = null;
  const entryCells = (e) => Array.from({ length: e.answer.length }, (_, i) => [e.row + (e.dir === 'down' ? i : 0), e.col + (e.dir === 'across' ? i : 0)]);
  const entryAt = (r, c, d) => puzzle.entries.find((e) => e.dir === d && entryCells(e).some(([rr, cc]) => rr === r && cc === c));
  const gridHtml = puzzle.cells.map((row, r) => row.map((cell, c) => (cell
    ? `<div class="xw-cell" data-r="${r}" data-c="${c}">${cell.num ? `<span class="xw-num">${cell.num}</span>` : ''}<input maxlength="1" autocomplete="off" autocapitalize="characters" spellcheck="false" aria-label="Row ${r + 1} column ${c + 1}"></div>`
    : '<div class="xw-block"></div>')).join('')).join('');
  const clues = (d) => puzzle.entries.filter((e) => e.dir === d).map((e) => `<li data-num="${e.num}" data-dir="${d}"><b>${e.num}</b> ${esc(e.clue)} <small>(${e.answer.length})</small></li>`).join('');
  el.innerHTML = `<div class="xw-wrap"><div class="xw-grid" style="grid-template-columns:repeat(${puzzle.cols},minmax(0,1fr));--cols:${puzzle.cols}">${gridHtml}</div>
    <div class="xw-side"><div class="xw-current" aria-live="polite"></div><div class="xw-clues"><div><h4>Across</h4><ol>${clues('across')}</ol></div><div><h4>Down</h4><ol>${clues('down')}</ol></div></div>
    <div class="xw-tools"><button class="btn" data-act="check">Check</button><button class="btn" data-act="hint">Hint (reveal a letter)</button><button class="btn ghost" data-act="reset">Reset</button><button class="btn ghost" data-act="reveal">Show answers</button></div>
    <div class="xw-score" aria-live="polite"></div></div></div>`;
  const inputs = {};
  el.querySelectorAll('.xw-cell').forEach((cellEl) => { inputs[`${cellEl.dataset.r},${cellEl.dataset.c}`] = cellEl.querySelector('input'); });
  for (const [k, v] of Object.entries(state.letters)) if (inputs[k]) inputs[k].value = v;
  const score = () => Math.max(0, 100 - state.hints * 8 - state.checks * 3);
  const highlight = () => {
    el.querySelectorAll('.xw-cell').forEach((c) => c.classList.remove('active', 'word'));
    el.querySelectorAll('.xw-clues li').forEach((li) => li.classList.remove('active'));
    if (!cur) return;
    let e = entryAt(cur[0], cur[1], dir);
    if (!e) { dir = dir === 'across' ? 'down' : 'across'; e = entryAt(cur[0], cur[1], dir); }
    if (!e) return;
    for (const [r, c] of entryCells(e)) inputs[`${r},${c}`].parentElement.classList.add('word');
    inputs[`${cur[0]},${cur[1]}`].parentElement.classList.add('active');
    el.querySelector(`.xw-clues li[data-num="${e.num}"][data-dir="${e.dir}"]`)?.classList.add('active');
    el.querySelector('.xw-current').innerHTML = `<b>${e.num} ${e.dir}</b> ${esc(e.clue)}`;
  };
  const focus = (r, c) => { const i = inputs[`${r},${c}`]; if (i) { cur = [r, c]; i.focus(); highlight(); } };
  const step = (delta) => {
    const e = entryAt(cur[0], cur[1], dir); if (!e) return;
    const list = entryCells(e); const idx = list.findIndex(([r, c]) => r === cur[0] && c === cur[1]);
    const next = list[idx + delta]; if (next) focus(next[0], next[1]);
  };
  const complete = () => puzzle.entries.every((e) => entryCells(e).every(([r, c], i) => (inputs[`${r},${c}`].value || '').toUpperCase() === e.answer[i]));
  const finish = () => {
    if (state.done) return;
    state.done = true; save();
    const mins = Math.max(1, Math.round((Date.now() - state.start) / 60000));
    const pts = state.revealed ? 0 : score();
    el.querySelector('.xw-score').innerHTML = state.revealed ? 'Answers shown. Come back tomorrow for a new puzzle!'
      : `<span class="win">🎉 Solved in about ${mins} min! Score: <b>${pts}</b>/100</span>`;
    el.querySelector('.xw-grid').classList.add('solved');
    progress.record(date, 'crossword', { points: pts, hints: state.hints, solved: !state.revealed });
  };
  const status = () => { if (!state.done) el.querySelector('.xw-score').textContent = `Score so far: ${score()}/100 · hints ${state.hints} · checks ${state.checks}`; };
  el.querySelectorAll('.xw-cell').forEach((cellEl) => {
    const r = +cellEl.dataset.r, c = +cellEl.dataset.c, input = cellEl.querySelector('input');
    input.addEventListener('focus', () => { cur = [r, c]; highlight(); });
    input.addEventListener('click', () => { if (cur && cur[0] === r && cur[1] === c && entryAt(r, c, dir === 'across' ? 'down' : 'across')) { dir = dir === 'across' ? 'down' : 'across'; } highlight(); });
    input.addEventListener('keydown', (ev) => {
      const moves = { ArrowRight: [0, 1, 'across'], ArrowLeft: [0, -1, 'across'], ArrowDown: [1, 0, 'down'], ArrowUp: [-1, 0, 'down'] };
      if (moves[ev.key]) { ev.preventDefault(); const [dr, dc, d] = moves[ev.key]; if (dir !== d && entryAt(r, c, d)) { dir = d; highlight(); return; } focus(r + dr, c + dc); }
      else if (ev.key === 'Backspace' && !input.value) { ev.preventDefault(); step(-1); const i = inputs[`${cur[0]},${cur[1]}`]; i.value = ''; delete state.letters[`${cur[0]},${cur[1]}`]; save(); }
      else if (ev.key === 'Tab') { ev.preventDefault(); const list = puzzle.entries; const e = entryAt(r, c, dir); const n = list[(list.indexOf(e) + (ev.shiftKey ? list.length - 1 : 1)) % list.length]; dir = n.dir; focus(n.row, n.col); }
    });
    input.addEventListener('input', () => {
      input.value = input.value.replace(/[^a-z]/gi, '').slice(-1).toUpperCase();
      cellEl.classList.remove('wrong');
      if (input.value) state.letters[`${r},${c}`] = input.value; else delete state.letters[`${r},${c}`];
      save();
      if (input.value) step(1);
      if (complete()) finish();
    });
  });
  el.querySelectorAll('.xw-clues li').forEach((li) => li.addEventListener('click', () => { const e = puzzle.entries.find((x) => x.num === +li.dataset.num && x.dir === li.dataset.dir); dir = e.dir; focus(e.row, e.col); }));
  el.querySelector('.xw-tools').addEventListener('click', (ev) => {
    const act = ev.target.dataset.act; if (!act) return;
    if (act === 'check') {
      state.checks++;
      let wrong = 0;
      for (const e of puzzle.entries) entryCells(e).forEach(([r, c], i) => { const inp = inputs[`${r},${c}`]; if (inp.value && inp.value !== e.answer[i]) { inp.parentElement.classList.add('wrong'); wrong++; } });
      el.querySelector('.xw-current').textContent = wrong ? `${wrong} letter${wrong > 1 ? 's' : ''} to fix (marked in red).` : 'Everything you have filled in so far is correct!';
    } else if (act === 'hint') {
      const target = cur && !(inputs[`${cur[0]},${cur[1]}`].value) ? cur : null;
      const fill = (r, c) => { const e = entryAt(r, c, 'across') || entryAt(r, c, 'down'); const i = entryCells(e).findIndex(([rr, cc]) => rr === r && cc === c); inputs[`${r},${c}`].value = e.answer[i]; inputs[`${r},${c}`].parentElement.classList.add('hinted'); state.letters[`${r},${c}`] = e.answer[i]; };
      if (target) fill(...target);
      else { const empty = Object.keys(inputs).filter((k) => !inputs[k].value); if (empty.length) fill(...empty[0].split(',').map(Number)); }
      state.hints++;
      if (complete()) finish();
    } else if (act === 'reset') {
      if (!confirmInline(ev.target)) return;
      state = { letters: {}, hints: 0, checks: 0, done: false, start: Date.now(), revealed: false };
      Object.values(inputs).forEach((i) => { i.value = ''; i.parentElement.classList.remove('wrong', 'hinted'); });
      el.querySelector('.xw-grid').classList.remove('solved');
    } else if (act === 'reveal') {
      if (!confirmInline(ev.target)) return;
      state.revealed = true;
      for (const e of puzzle.entries) entryCells(e).forEach(([r, c], i) => { inputs[`${r},${c}`].value = e.answer[i]; state.letters[`${r},${c}`] = e.answer[i]; });
      finish();
    }
    save(); status();
  });
  if (state.done) { el.querySelector('.xw-grid').classList.add('solved'); el.querySelector('.xw-score').textContent = state.revealed ? 'Answers shown for today.' : `Solved today! Score: ${score()}/100`; } else status();
}

// Two-click confirmation without browser dialogs.
function confirmInline(btn) {
  if (btn.dataset.armed) { delete btn.dataset.armed; btn.textContent = btn.dataset.label; return true; }
  btn.dataset.label = btn.textContent; btn.dataset.armed = '1'; btn.textContent = 'Click again to confirm';
  setTimeout(() => { if (btn.dataset.armed) { delete btn.dataset.armed; btn.textContent = btn.dataset.label; } }, 3000);
  return false;
}

// ---------------------------------------------------------------------------------------------- trivia
export function pickTrivia(bank, date, tags, count = 5) {
  const rand = seededRandom(`trivia-${date}`);
  const tagged = shuffle(bank.filter((q) => q.tags.some((t) => tags.includes(t))), rand).slice(0, 2);
  const rest = shuffle(bank.filter((q) => !tagged.includes(q)), rand);
  return [...tagged, ...rest].slice(0, count);
}

export function renderQuiz(el, questions, date, gameKey = 'trivia', title = '') {
  const saveKey = `gmny_${gameKey}_${date}`;
  let answers; try { answers = JSON.parse(localStorage.getItem(saveKey)) || {}; } catch { answers = {}; }
  const draw = () => {
    const done = Object.keys(answers).length;
    const correct = questions.filter((q, i) => answers[i] === q.a).length;
    el.innerHTML = `${title ? `<h4>${esc(title)}</h4>` : ''}<ol class="quiz">${questions.map((q, i) => {
      const a = answers[i];
      return `<li class="q ${a === undefined ? '' : a === q.a ? 'right' : 'wrong'}"><p class="q-text">${esc(q.q)}</p><div class="opts">${q.o.map((o, j) => `<button class="opt ${a !== undefined && j === q.a ? 'is-answer' : ''} ${a === j && j !== q.a ? 'is-picked' : ''}" data-q="${i}" data-o="${j}" ${a !== undefined ? 'disabled' : ''}>${esc(o)}</button>`).join('')}</div>
        ${a !== undefined ? `<p class="explain">${a === q.a ? '✅ Correct!' : `❌ The answer is <b>${esc(q.o[q.a])}</b>.`} ${esc(q.x)}</p>` : ''}</li>`;
    }).join('')}</ol><p class="quiz-score" aria-live="polite">${done === questions.length ? `You scored <b>${correct}/${questions.length}</b> today. ${correct === questions.length ? 'A true New Yorker! 🗽' : correct >= 3 ? 'Nicely done!' : 'Tomorrow is another chance.'}` : `${done}/${questions.length} answered`}</p>`;
  };
  el.addEventListener('click', (ev) => {
    const b = ev.target.closest('.opt'); if (!b || b.disabled) return;
    answers[+b.dataset.q] = +b.dataset.o;
    try { localStorage.setItem(saveKey, JSON.stringify(answers)); } catch { /* ignore */ }
    draw();
    if (Object.keys(answers).length === questions.length) {
      const correct = questions.filter((q, i) => answers[i] === q.a).length;
      progress.record(date, gameKey, { points: correct * 10, correct, of: questions.length });
    }
  });
  draw();
}

// ---------------------------------------------------------------------------------------------- 311 mystery
export function renderMystery(el, mysteries, date, monthLabel) {
  if (!mysteries || !mysteries.length) { el.innerHTML = '<p class="note">No 311 data available for today\'s mystery.</p>'; return; }
  const rand = seededRandom(`mystery-${date}`);
  const m = mysteries[Math.floor(rand() * mysteries.length)];
  const saveKey = `gmny_mystery_${date}`;
  let guesses; try { guesses = JSON.parse(localStorage.getItem(saveKey)) || []; } catch { guesses = []; }
  const solved = () => guesses.includes(m.answer);
  const draw = () => {
    const revealed = solved() || guesses.length >= 2;
    el.innerHTML = `<p class="mystery-q">${esc(m.question)}</p><div class="opts">${m.options.map((o) => `<button class="opt ${guesses.includes(o) ? (o === m.answer ? 'is-answer' : 'is-picked') : ''} ${revealed && o === m.answer ? 'is-answer' : ''}" data-o="${esc(o)}" ${revealed || guesses.includes(o) ? 'disabled' : ''}>${esc(o)}</button>`).join('')}</div>
      ${!revealed && guesses.length ? '<p class="explain">Not quite. One more guess!</p>' : ''}
      ${revealed ? `<div class="reveal"><p class="explain">${solved() ? (guesses.length === 1 ? '🕵️ First try! ' : '🔎 Got it! ') : '🧐 Case closed: '}${esc(m.explanation)}</p>
        ${hbars(m.bars.map((b) => ({ label: b.label, value: b.value, color: b.label === m.answer ? 'var(--accent)' : 'var(--accent-2)' })), { unit: m.bars[0].unit || '', digits: m.bars[0].unit ? 1 : 0, caption: m.question, valueLabel: m.bars[0].unit ? 'Change' : 'Requests' })}
        <p class="source">Source: NYC 311 via CitySignal, requests opened in ${esc(monthLabel(m.period))} (latest complete month).</p></div>` : ''}`;
  };
  el.addEventListener('click', (ev) => {
    const b = ev.target.closest('.opt'); if (!b || b.disabled) return;
    guesses.push(b.dataset.o);
    try { localStorage.setItem(saveKey, JSON.stringify(guesses)); } catch { /* ignore */ }
    if (solved() || guesses.length >= 2) progress.record(date, 'mystery', { points: solved() ? (guesses.length === 1 ? 30 : 15) : 0, firstTry: solved() && guesses.length === 1 });
    draw();
  });
  draw();
}

// ---------------------------------------------------------------------------------------------- guess the borough
const BOROUGH_FACTS = {
  BRONX: ['I\'m the only borough mostly on the mainland.', 'Hip-hop was born at a party on my Sedgwick Avenue in 1973.', 'Yankee Stadium and the New York Botanical Garden are mine.'],
  BROOKLYN: ['Coney Island\'s Cyclone has thrilled riders on my shore since 1927.', 'My famous bridge to Manhattan opened in 1883.', 'If I were a separate city, I would be one of the biggest in the United States.'],
  MANHATTAN: ['The Dutch called me New Amsterdam.', 'Central Park sits right in my middle.', 'Wall Street, Times Square and the Broadway theaters are all on my island.'],
  QUEENS: ['I\'m the largest borough by area.', 'Two World\'s Fairs (1939 and 1964) were held in my Flushing Meadows.', 'Both JFK and LaGuardia airports are on my land.'],
  'STATEN ISLAND': ['A free orange ferry connects me to Manhattan.', 'The NYC Marathon starts on my side of the Verrazzano-Narrows Bridge.', 'I\'m the least populous of the five boroughs.'],
};
export function renderGuessBorough(el, clues, date, monthLabel) {
  const codes = Object.keys(BOROUGH_FACTS);
  const rand = seededRandom(`borough-${date}`);
  const code = codes[Math.floor(rand() * codes.length)];
  const data = (clues && clues[code]) || { data_clues: [], label: code };
  const facts = shuffle(BOROUGH_FACTS[code], rand);
  const list = [...data.data_clues.slice(0, 2).map((t) => ({ t, kind: 'data' })), { t: facts[0], kind: 'fact' }, ...data.data_clues.slice(2).map((t) => ({ t, kind: 'data' })), { t: facts[1], kind: 'fact' }];
  const saveKey = `gmny_borough_${date}`;
  let st; try { st = JSON.parse(localStorage.getItem(saveKey)) || { shown: 1, guesses: [] }; } catch { st = { shown: 1, guesses: [] }; }
  const label = { BRONX: 'The Bronx', BROOKLYN: 'Brooklyn', MANHATTAN: 'Manhattan', QUEENS: 'Queens', 'STATEN ISLAND': 'Staten Island' };
  const won = () => st.guesses.includes(code);
  const over = () => won() || st.guesses.length >= 3 || st.shown > list.length;
  const draw = () => {
    const pts = Math.max(1, 6 - st.shown - (st.guesses.length - (won() ? 1 : 0)));
    el.innerHTML = `<ol class="clues">${list.slice(0, over() ? list.length : st.shown).map((c) => `<li class="clue ${c.kind}"><span class="tag">${c.kind === 'data' ? '311 data' : 'Fun fact'}</span> ${esc(c.t)}</li>`).join('')}</ol>
      <div class="opts">${codes.map((c) => `<button class="opt ${st.guesses.includes(c) ? (c === code ? 'is-answer' : 'is-picked') : ''} ${over() && c === code ? 'is-answer' : ''}" data-b="${c}" ${over() || st.guesses.includes(c) ? 'disabled' : ''}>${label[c]}</button>`).join('')}</div>
      ${!over() && st.shown < list.length ? '<button class="btn ghost" data-more>Give me another clue</button>' : ''}
      ${over() ? `<p class="explain">${won() ? `🎉 Yes, it's ${label[code]}! You earned <b>${pts * 5}</b> points.` : `It was <b>${label[code]}</b>.`} Data clues use requests opened in ${esc(monthLabel(data.period || ''))}.</p>` : ''}`;
  };
  el.addEventListener('click', (ev) => {
    if (ev.target.closest('[data-more]')) { st.shown++; }
    const b = ev.target.closest('.opt');
    if (b && !b.disabled) { st.guesses.push(b.dataset.b); if (!won() && st.shown < list.length) st.shown++; }
    try { localStorage.setItem(saveKey, JSON.stringify(st)); } catch { /* ignore */ }
    if (over() && b) progress.record(date, 'borough', { points: won() ? Math.max(1, 6 - st.shown - (st.guesses.length - 1)) * 5 : 0, clues: st.shown, won: won() });
    draw();
  });
  draw();
}

// ---------------------------------------------------------------------------------------------- daily challenge
const CHALLENGES = [
  { id: 'xw-clean', text: 'Solve the crossword with no more than one hint.', ok: (d) => d.crossword && d.crossword.solved && d.crossword.hints <= 1 },
  { id: 'trivia-4', text: 'Score at least 4 out of 5 in today\'s NYC trivia.', ok: (d) => d.trivia && d.trivia.correct >= 4 },
  { id: 'mystery-1', text: 'Crack the 311 Mystery of the Day on your first guess.', ok: (d) => d.mystery && d.mystery.firstTry },
  { id: 'borough-2', text: 'Guess the Borough using two clues or fewer.', ok: (d) => d.borough && d.borough.won && d.borough.clues <= 2 },
  { id: 'all-four', text: 'Play all four games today: crossword, trivia, mystery and Guess the Borough.', ok: (d) => d.crossword && d.trivia && d.mystery && d.borough },
  { id: 'explorer', text: 'Visit the Neighborhood of the Day and open its map.', ok: (d) => d.explorer },
];
export function todaysChallenge(date) { return CHALLENGES[Math.floor(seededRandom(`challenge-${date}`)() * CHALLENGES.length)]; }

export function renderProgress(el, date) {
  const draw = () => {
    const p = progress.load(), day = progress.day(date), ch = todaysChallenge(date);
    const done = ch.ok(day);
    if (done && !day.challenge) { progress.record(date, 'challenge', { points: 25, id: ch.id }); return; }
    const week = Array.from({ length: 7 }, (_, i) => addDays(date, i - 6));
    el.innerHTML = `<div class="challenge ${done ? 'done' : ''}"><span class="eyebrow">Today's challenge</span><p>${esc(ch.text)}</p><p class="ch-status">${done ? '✅ Completed! +25 bonus points' : 'Not done yet - good luck!'}</p></div>
      <div class="progress-stats"><div><b>${progress.streak(date)}</b><span>day streak</span></div><div><b>${num(progress.points())}</b><span>total points</span></div><div><b>${Object.keys(day).filter((k) => k !== 'explorer').length}</b><span>played today</span></div></div>
      <div class="week">${week.map((d) => `<span class="${p.days[d] && Object.keys(p.days[d]).length ? 'on' : ''} ${d === date ? 'today' : ''}" title="${d}">${['S', 'M', 'T', 'W', 'T', 'F', 'S'][new Date(d + 'T12:00:00Z').getUTCDay()]}</span>`).join('')}</div>
      <label class="track"><input type="checkbox" ${p.enabled ? 'checked' : ''}> Track my scores on this device (stored only in this browser)</label>`;
    el.querySelector('.track input').addEventListener('change', (ev) => { const q = progress.load(); q.enabled = ev.target.checked; progress.save(q); });
  };
  document.addEventListener('gmny:progress', draw);
  draw();
}
export { daysBetween };
