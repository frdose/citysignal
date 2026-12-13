# Good Morning, New York! ☀️🗽

*Your city. Your stories. Your morning.*

A daily newsletter website built on CitySignal: 311 headlines, satisfaction findings, the city's mood, daily games,
a neighborhood of the day, discovery picks, seasonal and UAE editions, and a Theme Studio to manage it all.

## Run it

From the `CivicPulse_AI` folder (same place you run CitySignal):

```bash
python -m newsletter.server
```

Then open **http://127.0.0.1:8765/** (newsletter) and **http://127.0.0.1:8765/studio.html** (Theme Studio).

* The server builds today's edition at start-up and again when the New York date changes.
* It prints an **admin token** for Theme Studio. Set `NEWSLETTER_ADMIN_TOKEN` to keep a fixed one.
* Data comes from `CIVICPULSE_DATA_DIR` (default `../CivicPulse_Data`), exactly as in CitySignal.
* There are no new dependencies: it uses Python's standard library plus CitySignal's own `intelligence.citydata`.
  Python 3.9+ is needed for time-zone support.

Other commands:

```bash
python -m newsletter.build_edition                  # rebuild site/data/edition.json only
python -m newsletter.build_edition --date 2026-12-25
python -m newsletter.server --port 9000 --no-build  # serve without rebuilding
python -m pytest tests/test_newsletter.py -q        # data checks (recomputes every figure from the CSVs)
node --experimental-default-type=module tests/newsletter_js_test.js   # calendar, themes, crossword
```

Add a link in the CitySignal sidebar (optional, 2 lines): see `newsletter/streamlit_link.py`.

## How it works

```
CivicPulse_Data/processed/*.csv ─┐
Stage 3 scans (ml/ml_outputs) ───┼─> intelligence.citydata (existing) ─> newsletter/edition.py ─> site/data/edition.json
content/*.json (editorial) ──────┘                                                                     │
                                                         site/index.html + js/*.js (renders, themes, games)
                                                         site/studio.html  ─> POST /api/theme-config ─> site/data/theme_config.json
```

* **`edition.py`** computes every statistic through CitySignal's `load_city()`, so the newsletter follows the
  same rules as the app: complete months only (partial October 2026 is left out), the request-level window kept
  separate, missing days shown as "no data", counts not per resident. Every block carries its period.
* **Satisfaction** uses the 311 *resolution satisfaction survey* (people rating how their request was handled) and
  the 311 *call-centre survey*. The page says clearly that neither is a general survey of residents.
* **"AI-generated" explanation**: the summary at the top is written by fixed rules from the figures, so it needs no
  paid API. It is labelled as such. Hooking up an LLM later would be a small change in `edition.narrative()`.
* **Games** are generated in the browser, seeded by the date, so everyone gets the same puzzle each day. The
  crossword is built daily from `content/crossword.json`, using the day's occasion words first. The 311 Mystery and
  the data clues in Guess the Borough come from the real data in `edition.json`. Scores and streaks stay in the
  reader's browser, and readers can switch tracking off.

## How themes are chosen

Priority, highest first:

1. **Preview** (Theme Studio only)
2. **Manual theme** set in Theme Studio. This always overrides automatic scheduling.
3. **Scheduled theme** for a date range (Theme Studio → Schedule)
4. **Occasions** from `content/occasions.json`. If several fall on the same day, the highest priority wins, or the
   editor picks the main one and can combine decorations for that day.
5. **Season** (winter, spring, summer, autumn)
6. **Classic**

NYC occasions use the **New York** date; UAE occasions (National Day, Flag Day, Commemoration Day, Emirati Women's
Day, Environment Day, Ramadan, Eids) use the **Dubai** date. Ramadan and both Eids are computed with the
Umm al-Qura Hijri calendar built into browsers (no API). Theme Studio can shift them by ±1–2 days, or set the exact
official dates once the UAE announces them. Easter, Thanksgiving and Marathon Sunday are calculated each year.

## Theme Studio

| Tab | What you can do |
|---|---|
| Theme | Automatic or manual edition, preview any theme, turn automatic scheduling off, return to classic |
| Animations & decorations | Master animation switch, effects, characters, garlands, density; per-theme character, garland, effects and extra images |
| Colors | Accent, highlight, background and text colors for any theme |
| Custom themes | Create, edit and delete your own themes (based on any built-in theme) |
| Schedule | Themes for date ranges (New York or Dubai time); choose the main theme or combine decorations on days with several occasions |
| Occasions & Hijri | Hijri shifts, official Ramadan/Eid dates, switch occasions on and off, preview any occasion |
| Assets | Upload decorative images (PNG/JPEG/GIF/WEBP/SVG, max 2 MB) or add them by path/URL |
| Publish | Publish to the site (admin token), publish to this browser only, export/import JSON, discard the draft |

The preview pane shows the real newsletter. Pick any date to see what the calendar would show, and switch between
desktop, tablet and mobile widths. Drafts are saved in your browser until you publish. Each publish keeps a backup
in `site/data/theme_config_history/`.

## Files

```
newsletter/
  __init__.py
  edition.py            data story built on intelligence.citydata (headlines, mood, satisfaction, games data, wrap-up)
  build_edition.py      CLI: writes site/data/edition.json (+ dated copy in site/data/archive/)
  server.py             stdlib web server, daily rebuild, Theme Studio API (publish, upload)
  streamlit_link.py     optional sidebar link for CitySignal
  site/
    index.html          the newsletter
    studio.html         Theme Studio
    css/newsletter.css, css/studio.css
    js/app.js           page assembly
    js/calendar.js      time zones, occasions, Hijri, Easter, seeded randomness
    js/themes.js        29 themes, resolution rules, particles
    js/art.js           original SVG illustrations (skyline, characters, discovery art, garlands)
    js/charts.js        dependency-free charts with tooltips and data tables
    js/games.js         crossword generator + UI, trivia, 311 mystery, guess the borough, daily challenge
    js/config.js        theme config loading/publishing
    js/studio.js        Theme Studio
    content/            editorial JSON: occasions, trivia, crossword words, neighborhoods, discovery, thoughts, NYC meets UAE
    data/edition.json   generated edition;  data/theme_config.json  published theme config
    assets/uploads/     images uploaded in Theme Studio
tests/test_newsletter.py, tests/newsletter_js_test.js
```

## Notes and limits

* The data is monthly and ends at the latest complete month in your data folder (currently September 2026), with
  a request-level snapshot from 30 September to 16 October 2026. The newsletter says so on every block, and it
  is not presented as live data.
* CitySignal tracks five core 311 services, so "top categories" are ranked among those five. Noise and other 311
  categories are not in the data.
* Neighborhood 311 figures use ZIP codes as an approximation of neighborhood borders.
* Photos: the site ships with original illustrations. Add your own licensed photos through Theme Studio uploads and
  the `photo` field in `content/discovery.json`.
* Fonts (Playfair Display, Source Serif 4, Inter, Amiri) load from Google Fonts. Offline, the page falls back to
  system serif and sans fonts. Maps use OpenStreetMap embeds.
