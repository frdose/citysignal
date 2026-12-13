// Original SVG illustrations for Good Morning, New York! (no external images needed).
// Colors come from CSS variables so every theme recolors them.

const svg = (body, vb = '0 0 120 120', cls = '') =>
  `<svg class="art ${cls}" viewBox="${vb}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">${body}</svg>`;
const A = 'var(--accent)', B = 'var(--accent-2)', INK = 'var(--ink)', PAPER = 'var(--paper)', SOFT = 'var(--accent-soft)';

// ---- hero skyline -----------------------------------------------------------------------------
export function skyline(kind = 'day') {
  const sky = kind === 'night'
    ? `<circle cx="1040" cy="70" r="34" fill="${PAPER}" opacity=".9"/><circle cx="1056" cy="60" r="30" fill="var(--hero-sky)"/>`
    : `<circle class="sun" cx="1020" cy="92" r="46" fill="${A}" opacity=".85"/>`;
  const windows = [];
  for (let x = 90; x < 1180; x += 22) for (let y = 250; y < 330; y += 18) if (((x * 7 + y * 3) % 11) < 4) windows.push(`<rect x="${x}" y="${y}" width="6" height="8" rx="1"/>`);
  return `<svg class="hero-skyline" viewBox="0 0 1200 360" preserveAspectRatio="xMidYMax slice" aria-hidden="true">
    <rect width="1200" height="360" fill="var(--hero-sky)"/>${sky}
    <g fill="var(--hero-far)">
      <rect x="40" y="210" width="70" height="150"/><rect x="120" y="180" width="54" height="180"/><rect x="190" y="230" width="80" height="130"/>
      <rect x="880" y="190" width="60" height="170"/><rect x="950" y="225" width="90" height="135"/><rect x="1060" y="200" width="66" height="160"/><rect x="1130" y="240" width="70" height="120"/>
    </g>
    <g fill="var(--hero-mid)">
      <path d="M300 360V150h20v-30h10V60h4V20h2v40h4v60h10v30h20v210z"/>
      <path d="M430 360V190l40-80 40 80v170z"/><path d="M455 160h30M450 175h40" stroke="var(--hero-sky)" stroke-width="3"/>
      <rect x="540" y="170" width="70" height="190"/><rect x="620" y="210" width="60" height="150"/>
      <path d="M700 360V120l30-20 30 20v240z"/><rect x="780" y="160" width="80" height="200"/>
      <rect x="230" y="260" width="60" height="100"/>
    </g>
    <g fill="${PAPER}" opacity=".55">${windows.join('')}</g>
    <path d="M0 330 Q 300 300 600 330 T 1200 330 V360H0z" fill="var(--hero-water)"/>
    <g stroke="var(--hero-near)" stroke-width="5" fill="none">
      <path d="M0 312 L1200 312"/><path d="M140 312 L140 240 M170 312 L170 240"/><path d="M140 240 Q 155 230 170 240"/>
      <path d="M155 240 Q 60 300 0 304 M155 240 Q 260 300 380 310"/>
    </g>
  </svg>`;
}

// ---- corner characters ------------------------------------------------------------------------
const C = {
  snowman: `<circle cx="60" cy="88" r="26" fill="#fff" stroke="${INK}" stroke-width="2"/><circle cx="60" cy="48" r="19" fill="#fff" stroke="${INK}" stroke-width="2"/>
    <rect x="44" y="20" width="32" height="8" rx="2" fill="${INK}"/><rect x="49" y="4" width="22" height="18" rx="3" fill="${INK}"/><rect x="49" y="16" width="22" height="4" fill="${A}"/>
    <circle cx="53" cy="45" r="2.4" fill="${INK}"/><circle cx="67" cy="45" r="2.4" fill="${INK}"/><path d="M60 50 l12 3 -12 2z" fill="#f08a24"/>
    <path d="M52 56 q8 6 16 0" stroke="${INK}" stroke-width="2" fill="none"/><path d="M42 64 q18 10 36 0 l3 9 q-21 10 -42 0z" fill="${A}"/><rect x="66" y="66" width="8" height="20" rx="3" fill="${A}"/>
    <circle cx="60" cy="80" r="2.6" fill="${INK}"/><circle cx="60" cy="92" r="2.6" fill="${INK}"/><path d="M36 74 L16 60 M84 74 L104 58" stroke="#7a4a22" stroke-width="3" stroke-linecap="round"/>
    <circle cx="48" cy="52" r="3" fill="#f6a5b5" opacity=".7"/><circle cx="72" cy="52" r="3" fill="#f6a5b5" opacity=".7"/>`,
  ghost: `<path d="M30 104V56a30 30 0 0 1 60 0v48l-10-8-10 8-10-8-10 8-10-8z" fill="#fff" stroke="${INK}" stroke-width="2"/>
    <ellipse cx="50" cy="58" rx="4" ry="6" fill="${INK}"/><ellipse cx="70" cy="58" rx="4" ry="6" fill="${INK}"/><ellipse cx="60" cy="74" rx="5" ry="4" fill="${INK}"/>
    <circle cx="44" cy="68" r="4" fill="#f6a5b5" opacity=".7"/><circle cx="76" cy="68" r="4" fill="#f6a5b5" opacity=".7"/>`,
  pumpkin: `<path d="M60 30 q2-14 10-16" stroke="#3f6b2a" stroke-width="5" fill="none" stroke-linecap="round"/>
    <ellipse cx="40" cy="70" rx="22" ry="30" fill="#e8742a"/><ellipse cx="80" cy="70" rx="22" ry="30" fill="#e8742a"/><ellipse cx="60" cy="70" rx="22" ry="32" fill="#f28c38"/>
    <path d="M47 62l6-8 6 8zM61 62l6-8 6 8z" fill="${INK}"/><path d="M45 78 q15 12 30 0 q-15 4 -30 0z" fill="${INK}"/>`,
  turkey: `<g fill="none" stroke-width="10" stroke-linecap="round"><path d="M60 72 L30 30" stroke="#c0392b"/><path d="M60 72 L48 22" stroke="#e67e22"/><path d="M60 72 L72 22" stroke="#f1c40f"/><path d="M60 72 L90 30" stroke="#c0392b"/><path d="M60 72 L22 52" stroke="#e67e22"/><path d="M60 72 L98 52" stroke="#e67e22"/></g>
    <ellipse cx="60" cy="80" rx="24" ry="22" fill="#8b5a2b"/><circle cx="60" cy="52" r="13" fill="#a0693a"/><circle cx="55" cy="49" r="2.4" fill="${INK}"/><circle cx="65" cy="49" r="2.4" fill="${INK}"/>
    <path d="M57 55 l3 6 3-6z" fill="#f0a500"/><path d="M63 57 q4 6 0 10" stroke="#d9343a" stroke-width="3" fill="none"/><path d="M50 102v10M70 102v10" stroke="#f0a500" stroke-width="3"/>`,
  heart: `<path d="M60 104 C10 70 18 30 42 30 c10 0 16 8 18 14 c2-6 8-14 18-14 c24 0 32 40 -18 74z" fill="${A}"/>
    <circle cx="48" cy="62" r="3" fill="${INK}"/><circle cx="72" cy="62" r="3" fill="${INK}"/><path d="M54 72 q6 6 12 0" stroke="${INK}" stroke-width="2.4" fill="none"/>
    <circle cx="42" cy="70" r="4" fill="#fff" opacity=".45"/><circle cx="78" cy="70" r="4" fill="#fff" opacity=".45"/><path d="M40 40 q-6 6 -4 14" stroke="#fff" stroke-width="4" opacity=".5" fill="none" stroke-linecap="round"/>`,
  bunny: `<ellipse cx="46" cy="30" rx="9" ry="24" fill="#fff" stroke="${INK}" stroke-width="2"/><ellipse cx="74" cy="30" rx="9" ry="24" fill="#fff" stroke="${INK}" stroke-width="2"/>
    <ellipse cx="46" cy="32" rx="4" ry="16" fill="#f6a5b5"/><ellipse cx="74" cy="32" rx="4" ry="16" fill="#f6a5b5"/><circle cx="60" cy="72" r="30" fill="#fff" stroke="${INK}" stroke-width="2"/>
    <circle cx="50" cy="68" r="3" fill="${INK}"/><circle cx="70" cy="68" r="3" fill="${INK}"/><path d="M57 76 h6 l-3 4z" fill="#f08aa0"/><path d="M60 80 q-5 6 -10 2 M60 80 q5 6 10 2" stroke="${INK}" stroke-width="2" fill="none"/>
    <ellipse cx="88" cy="96" rx="10" ry="13" fill="${B}"/><path d="M80 94 q8 -4 16 0" stroke="#fff" stroke-width="2" fill="none"/>`,
  sun: `<g stroke="${A}" stroke-width="6" stroke-linecap="round">${[0, 45, 90, 135, 180, 225, 270, 315].map((a) => `<path transform="rotate(${a} 60 60)" d="M60 8v14"/>`).join('')}</g>
    <circle cx="60" cy="60" r="30" fill="${A}"/><path d="M44 58 q6-6 12 0 M64 58 q6-6 12 0" stroke="${INK}" stroke-width="3" fill="none"/><path d="M48 70 q12 10 24 0" stroke="${INK}" stroke-width="3" fill="none"/>
    <circle cx="44" cy="68" r="4" fill="#f6a5b5" opacity=".7"/><circle cx="76" cy="68" r="4" fill="#f6a5b5" opacity=".7"/>`,
  icecream: `<path d="M40 60 L60 112 L80 60z" fill="#e3a857"/><path d="M44 66 L76 66 M48 78 L72 78 M52 90 L68 90" stroke="#b37b33" stroke-width="2"/>
    <circle cx="48" cy="52" r="16" fill="#f6a5b5"/><circle cx="72" cy="52" r="16" fill="${B}"/><circle cx="60" cy="36" r="16" fill="#fff6e0"/><circle cx="60" cy="18" r="5" fill="#d9343a"/>
    <circle cx="55" cy="36" r="2" fill="${INK}"/><circle cx="65" cy="36" r="2" fill="${INK}"/><path d="M56 42 q4 3 8 0" stroke="${INK}" stroke-width="2" fill="none"/>`,
  leaf: `<path d="M60 108 C20 80 20 30 60 10 C100 30 100 80 60 108z" fill="${A}"/><path d="M60 108 V20 M60 50 L42 36 M60 66 L80 50 M60 82 L40 70" stroke="${B}" stroke-width="3" fill="none"/>`,
  lantern: `<path d="M60 2 v12" stroke="${B}" stroke-width="3"/><path d="M48 14 h24 l6 12 h-36z" fill="${B}"/><path d="M42 26 h36 l8 54 h-52z" fill="${A}" opacity=".9"/>
    <path d="M50 30 l-4 46 M60 30 v46 M70 30 l4 46" stroke="${B}" stroke-width="2"/><ellipse cx="60" cy="56" rx="9" ry="13" fill="#ffd66b" class="glow"/>
    <path d="M34 80 h52 l-8 12 h-36z" fill="${B}"/><path d="M60 92 v14" stroke="${B}" stroke-width="3"/><circle cx="60" cy="110" r="4" fill="${B}"/>`,
  crescent: `<path d="M74 14 A48 48 0 1 0 104 92 A40 40 0 1 1 74 14z" fill="#f4c542"/><path d="M90 34 l3 7 7 1 -5 5 1 7 -6-3 -6 3 1-7 -5-5 7-1z" fill="#f4c542"/>`,
  falcon: `<path d="M20 70 Q 46 40 70 46 L96 30 Q 92 52 80 58 L104 70 Q 80 74 66 72 Q 44 84 20 70z" fill="#8a6a4a"/><circle cx="78" cy="46" r="3" fill="${INK}"/><path d="M94 40 l8 4 -8 2z" fill="#f0a500"/>
    <path d="M40 66 q12 4 24 0" stroke="#5d4630" stroke-width="2" fill="none"/>`,
  uaeflag: `<rect x="12" y="10" width="6" height="104" rx="3" fill="#6b6b6b"/><rect x="18" y="16" width="26" height="60" fill="#d9262c"/><rect x="44" y="16" width="64" height="20" fill="#00843d"/>
    <rect x="44" y="36" width="64" height="20" fill="#fff" stroke="#ddd"/><rect x="44" y="56" width="64" height="20" fill="#000"/>`,
  pizza: `<path d="M60 112 L18 26 Q60 8 102 26z" fill="#f3c15b"/><path d="M18 26 Q60 8 102 26 L98 34 Q60 18 22 34z" fill="#c9852c"/>
    <circle cx="50" cy="44" r="7" fill="#c0392b"/><circle cx="72" cy="50" r="7" fill="#c0392b"/><circle cx="60" cy="72" r="7" fill="#c0392b"/>
    <circle cx="54" cy="58" r="2" fill="${INK}"/><circle cx="66" cy="58" r="2" fill="${INK}"/><path d="M56 64 q4 3 8 0" stroke="${INK}" stroke-width="2" fill="none"/>`,
  coffee: `<path d="M30 40 h56 l-6 66 h-44z" fill="#fff" stroke="${INK}" stroke-width="2"/><path d="M34 54 h48 M36 92 h44" stroke="#1f5fa8" stroke-width="5"/><path d="M28 34 h60 v8 h-60z" fill="#1f5fa8"/>
    <path d="M48 26 q-4-8 2-16 M62 26 q-4-8 2-16 M76 26 q-4-8 2-16" stroke="${INK}" stroke-width="2" fill="none" opacity=".5"/>
    <circle cx="50" cy="72" r="2.4" fill="${INK}"/><circle cx="66" cy="72" r="2.4" fill="${INK}"/><path d="M53 79 q5 4 10 0" stroke="${INK}" stroke-width="2" fill="none"/>`,
  book: `<path d="M14 30 Q 36 20 60 32 Q 84 20 106 30 V100 Q 84 90 60 102 Q 36 90 14 100z" fill="#fff" stroke="${INK}" stroke-width="2"/><path d="M60 32 V102" stroke="${INK}" stroke-width="2"/>
    <path d="M24 44 q16-6 28 0 M24 56 q16-6 28 0 M68 44 q16-6 28 0 M68 56 q16-6 28 0" stroke="${A}" stroke-width="2" fill="none"/>`,
  film: `<circle cx="60" cy="60" r="44" fill="${INK}"/><circle cx="60" cy="60" r="8" fill="${PAPER}"/>${[0, 72, 144, 216, 288].map((a) => `<circle transform="rotate(${a} 60 60)" cx="60" cy="32" r="10" fill="${PAPER}"/>`).join('')}`,
  dog: `<ellipse cx="60" cy="70" rx="32" ry="30" fill="#d9a066"/><ellipse cx="32" cy="56" rx="10" ry="22" fill="#8a5a2b" transform="rotate(20 32 56)"/><ellipse cx="88" cy="56" rx="10" ry="22" fill="#8a5a2b" transform="rotate(-20 88 56)"/>
    <circle cx="50" cy="64" r="3.5" fill="${INK}"/><circle cx="70" cy="64" r="3.5" fill="${INK}"/><ellipse cx="60" cy="76" rx="7" ry="5" fill="${INK}"/><path d="M60 81 q0 8 6 8" stroke="#e05a7a" stroke-width="4" fill="none"/>`,
  globe: `<circle cx="60" cy="60" r="46" fill="#4aa3df"/><path d="M34 34 q14-6 22 6 q-4 12 6 16 q4 14 -10 20 q-14-4 -18-22z M70 24 q16 4 24 18 q-10 6 -18 0 q-10-6 -6-18z M74 72 q12-4 18 8 q-6 14 -18 12z" fill="#4caf50"/>
    <circle cx="50" cy="60" r="3" fill="${INK}"/><circle cx="70" cy="60" r="3" fill="${INK}"/><path d="M54 70 q6 5 12 0" stroke="${INK}" stroke-width="2.4" fill="none"/>`,
  note: `<path d="M44 92 V28 L92 18 V80" stroke="${INK}" stroke-width="6" fill="none"/><path d="M44 28 L92 18 V30 L44 40z" fill="${INK}"/><ellipse cx="34" cy="92" rx="14" ry="10" fill="${A}"/><ellipse cx="82" cy="82" rx="14" ry="10" fill="${B}"/>`,
  shoe: `<path d="M14 84 Q 16 60 34 58 L 56 46 Q 64 66 84 68 Q 106 70 108 88 H14z" fill="${A}"/><path d="M14 88 h94 v8 h-94z" fill="#fff" stroke="${INK}" stroke-width="2"/><path d="M42 56 l8 10 M50 52 l8 10 M58 50 l6 10" stroke="#fff" stroke-width="3"/>`,
  balloon: `<ellipse cx="60" cy="48" rx="32" ry="38" fill="${A}"/><path d="M56 86 h8 l-4 6z" fill="${A}"/><path d="M60 92 q-8 10 0 20" stroke="${INK}" stroke-width="2" fill="none"/>
    <circle cx="50" cy="44" r="3" fill="${INK}"/><circle cx="70" cy="44" r="3" fill="${INK}"/><path d="M52 56 q8 6 16 0" stroke="${INK}" stroke-width="2.4" fill="none"/><ellipse cx="44" cy="30" rx="6" ry="10" fill="#fff" opacity=".35"/>`,
  firework: `${Array.from({ length: 12 }, (_, i) => `<path transform="rotate(${i * 30} 60 60)" d="M60 46 V14" stroke="${i % 2 ? A : B}" stroke-width="4" stroke-linecap="round"/><circle transform="rotate(${i * 30} 60 60)" cx="60" cy="8" r="4" fill="${i % 2 ? B : A}"/>`).join('')}<circle cx="60" cy="60" r="6" fill="#f4c542"/>`,
  flower: `${[0, 72, 144, 216, 288].map((a) => `<ellipse transform="rotate(${a} 60 60)" cx="60" cy="34" rx="14" ry="22" fill="${A}"/>`).join('')}<circle cx="60" cy="60" r="14" fill="#f4c542"/><path d="M60 82 V116" stroke="#3f8a3a" stroke-width="5"/>`,
  palm: `<path d="M60 116 V52" stroke="#7a5230" stroke-width="7"/><g fill="#2e7d32"><path d="M60 52 Q30 30 8 44 Q34 40 60 56z"/><path d="M60 52 Q90 30 112 44 Q86 40 60 56z"/><path d="M60 50 Q46 16 22 14 Q46 28 58 54z"/><path d="M60 50 Q74 16 98 14 Q74 28 62 54z"/></g><circle cx="56" cy="58" r="5" fill="#7a4a1a"/><circle cx="64" cy="60" r="5" fill="#7a4a1a"/>`,
  bowl: `<path d="M14 58 h92 q-4 40 -46 44 q-42 -4 -46 -44z" fill="${A}"/><path d="M30 58 q10-24 30-10 q20-18 30 10" fill="#f3d36b"/><path d="M80 30 L98 12 M86 34 L106 18" stroke="${INK}" stroke-width="3"/>`,
  burj: `<path d="M60 4 L64 40 L70 44 L72 80 L80 86 L82 116 H38 L40 86 L48 80 L50 44 L56 40z" fill="${B}"/><path d="M60 4 V116" stroke="${PAPER}" stroke-width="2" opacity=".5"/>`,
  star: `<path d="M60 10 l14 32 34 3 -26 22 8 34 -30-18 -30 18 8-34 -26-22 34-3z" fill="#f4c542"/>`,
};
export function character(name) { return C[name] ? svg(C[name]) : ''; }
export const CHARACTERS = Object.keys(C);

// ---- discovery card art -----------------------------------------------------------------------
const D = {
  pizza: C.pizza, coffee: C.coffee, book: C.book, film: C.film, beach: C.sun, blossom: C.flower,
  bagel: `<circle cx="60" cy="62" r="40" fill="#d9a35a"/><circle cx="60" cy="62" r="13" fill="${SOFT}"/>${Array.from({ length: 18 }, (_, i) => `<circle cx="${60 + 26 * Math.cos(i)}" cy="${62 + 26 * Math.sin(i)}" r="1.8" fill="${INK}" opacity=".6"/>`).join('')}`,
  deli: `<path d="M22 60 h76 q0 30 -38 30 q-38 0 -38 -30z" fill="#e8c38a"/><path d="M24 56 h72 v8 h-72z" fill="#c0392b"/><path d="M24 50 q36 -14 72 0 v6 h-72z" fill="#d8a066"/><path d="M28 70 h64" stroke="#8a5a2b" stroke-width="2"/>`,
  cart: `<rect x="18" y="40" width="84" height="46" rx="6" fill="${A}"/><path d="M14 40 h92 l-8 -18 h-76z" fill="${B}"/><circle cx="36" cy="94" r="10" fill="${INK}"/><circle cx="84" cy="94" r="10" fill="${INK}"/><rect x="30" y="52" width="60" height="16" rx="3" fill="${PAPER}"/>`,
  market: `<path d="M10 44 h100 l-10 -24 h-80z" fill="${A}"/><path d="M10 44 h20 v6 a10 10 0 0 1 -20 0z M50 44 h20 v6 a10 10 0 0 1 -20 0z M90 44 h20 v6 a10 10 0 0 1 -20 0z" fill="${PAPER}"/><rect x="18" y="56" width="84" height="44" fill="${B}" opacity=".85"/><circle cx="40" cy="72" r="8" fill="#e8742a"/><circle cx="60" cy="72" r="8" fill="#c0392b"/><circle cx="80" cy="72" r="8" fill="#6aa84f"/>`,
  lighthouse: `<path d="M48 108 L54 34 h12 l6 74z" fill="#d9262c"/><rect x="50" y="22" width="20" height="14" fill="${INK}"/><path d="M46 22 h28 l-14 -12z" fill="${INK}"/><path d="M70 28 L110 16 V40z" fill="#f4c542" opacity=".6"/><path d="M8 108 h104" stroke="${B}" stroke-width="6"/>`,
  garden: `<circle cx="40" cy="56" r="26" fill="#d97a2b"/><circle cx="78" cy="50" r="30" fill="#c0392b"/><circle cx="62" cy="70" r="22" fill="#e8a33b"/><path d="M40 80 v30 M78 78 v32 M62 90 v20" stroke="#6b4a2b" stroke-width="5"/>`,
  park: `<circle cx="40" cy="52" r="24" fill="#3f8a3a"/><circle cx="80" cy="46" r="28" fill="#4caf50"/><path d="M40 74 v30 M80 72 v32" stroke="#6b4a2b" stroke-width="5"/><path d="M8 104 h104" stroke="#3f8a3a" stroke-width="6"/><rect x="48" y="90" width="26" height="5" fill="${INK}"/>`,
  bridge: `<path d="M4 90 h112" stroke="${INK}" stroke-width="5"/><path d="M30 90 V28 M90 90 V28" stroke="${INK}" stroke-width="8"/><path d="M30 34 Q60 70 90 34 M4 70 Q16 64 30 34 M116 70 Q104 64 90 34" stroke="${A}" stroke-width="3" fill="none"/><path d="M24 40 q6 -12 12 0 M84 40 q6 -12 12 0" stroke="${PAPER}" stroke-width="3" fill="none"/>`,
  museum: `<path d="M10 40 L60 12 L110 40z" fill="${B}"/><rect x="14" y="40" width="92" height="8" fill="${INK}"/>${[22, 42, 62, 82].map((x) => `<rect x="${x}" y="52" width="10" height="42" fill="${A}"/>`).join('')}<rect x="10" y="96" width="100" height="10" fill="${INK}"/>`,
  ferry: `<path d="M10 76 h100 l-14 22 h-72z" fill="#f08a24"/><rect x="26" y="56" width="66" height="20" fill="#f6a53b"/><rect x="40" y="42" width="38" height="14" fill="#f6a53b"/>${[32, 46, 60, 74].map((x) => `<rect x="${x}" y="61" width="9" height="9" fill="${PAPER}"/>`).join('')}<path d="M4 106 q14 -8 28 0 t28 0 t28 0 t28 0" stroke="#4aa3df" stroke-width="4" fill="none"/>`,
  skyline: `<rect x="14" y="56" width="18" height="54" fill="${B}"/><path d="M38 110 V34 h6 v-14 h2 v14 h6 v76z" fill="${INK}"/><rect x="58" y="48" width="20" height="62" fill="${A}"/><path d="M84 110 V60 l10 -16 10 16 v50z" fill="${B}"/>`,
  lights: `<path d="M4 30 Q60 70 116 30" stroke="${INK}" stroke-width="2" fill="none"/>${[16, 34, 52, 70, 88, 106].map((x, i) => `<ellipse cx="${x}" cy="${30 + 40 * Math.sin(Math.PI * x / 120) * 0.62}" rx="6" ry="9" fill="${['#d9262c', '#f4c542', '#3f8a3a', '#2a78d6'][i % 4]}"/>`).join('')}<rect x="30" y="74" width="60" height="34" rx="4" fill="${A}"/><path d="M60 74 v34 M30 90 h60" stroke="#f4c542" stroke-width="5"/>`,
};
export function discoveryArt(name) { return svg(D[name] || D.skyline, '0 0 120 120', 'disc-art'); }

// ---- garlands along the masthead --------------------------------------------------------------
export function garland(kind, count = 24) {
  const items = [];
  for (let i = 0; i < count; i++) {
    const x = (i + 0.5) * (1200 / count), y = 12 + 10 * Math.sin((i / count) * Math.PI * 4);
    if (kind === 'lights') items.push(`<line x1="${x}" y1="${y - 8}" x2="${x}" y2="${y}" stroke="#2b2b2b" stroke-width="2"/><ellipse class="bulb b${i % 4}" cx="${x}" cy="${y + 7}" rx="5" ry="8"/>`);
    else if (kind === 'bunting' || kind === 'uae') items.push(`<path d="M${x - 18} ${y - 6} L${x + 18} ${y - 6} L${x} ${y + 18}z" class="flag f${i % 4}"/>`);
    else if (kind === 'leaves') items.push(`<path transform="translate(${x} ${y}) rotate(${(i * 47) % 360})" d="M0 -10 C10 -4 10 6 0 12 C-10 6 -10 -4 0 -10z" class="leafg l${i % 3}"/>`);
    else if (kind === 'hearts') items.push(`<path transform="translate(${x} ${y}) scale(.8)" d="M0 12 C-14 2 -12 -10 -5 -10 C-2 -10 0 -7 0 -5 C0 -7 2 -10 5 -10 C12 -10 14 2 0 12z" class="heartg h${i % 2}"/>`);
    else if (kind === 'lanterns') items.push(i % 3 ? '' : `<line x1="${x}" y1="0" x2="${x}" y2="${y + 6}" stroke="#b08d3a"/><g transform="translate(${x - 9} ${y + 6}) scale(.15)">${C.lantern}</g>`);
    else if (kind === 'stars') items.push(`<path transform="translate(${x} ${y + 6}) scale(.16)" d="${'M0 -50 l14 32 34 3 -26 22 8 34 -30-18 -30 18 8-34 -26-22 34-3z'}" fill="#f4c542"/>`);
  }
  const path = kind === 'lanterns' || kind === 'stars' ? '' : `<path d="M0 6 ${Array.from({ length: count }, (_, i) => `L${(i + 0.5) * (1200 / count)} ${4 + 10 * Math.sin((i / count) * Math.PI * 4)}`).join(' ')} L1200 6" stroke="var(--ink-2)" stroke-width="1.5" fill="none" opacity=".6"/>`;
  return `<svg class="garland garland-${kind}" viewBox="0 0 1200 44" preserveAspectRatio="none" aria-hidden="true">${path}${items.join('')}</svg>`;
}

// Subtle background patterns (data URIs)
export const PATTERNS = {
  arabesque: `url("data:image/svg+xml,${encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64"><g fill="none" stroke="#b08d3a" stroke-opacity=".16" stroke-width="1.2"><path d="M32 4 L40 24 L60 32 L40 40 L32 60 L24 40 L4 32 L24 24z"/><circle cx="32" cy="32" r="8"/><path d="M0 0 L12 12 M64 0 L52 12 M0 64 L12 52 M64 64 L52 52"/></g></svg>')}")`,
  dots: `url("data:image/svg+xml,${encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="22" height="22"><circle cx="2" cy="2" r="1.2" fill="#000" fill-opacity=".06"/></svg>')}")`,
  checks: `url("data:image/svg+xml,${encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><path d="M0 20h40M20 0v40" stroke="#c0392b" stroke-opacity=".035" stroke-width="6"/></svg>')}")`,
  none: 'none',
};
