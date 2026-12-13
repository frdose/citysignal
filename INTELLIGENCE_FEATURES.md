# CitySignal intelligence features (v4, November 2026)

## In the main CitySignal application (system/app.py)

Early Warning, the What-If Simulator and the City Analyst are pages of the main application, started as before with
**`system/Run CitySignal.bat`** (or `python -m streamlit run app.py` in `system/`). No second application is needed.

* **Sidebar:** three pages after Outcome Monitoring — *⚠ Early Warning* (its label shows how many signals need
  investigation), *⇄ What-If Simulator* and *✦ City Analyst*. The System Pulse card shows the number of early
  warnings to investigate and how many of them no Phase 5 decision covers.
* **Overview:** an Early Warning alert panel above the management KPIs lists the most urgent signals; *Open Early
  Warning* and *View signal #n* open them.
* **Working together:** a signal opens the What-If Simulator for its service and borough, asks the City Analyst about
  it, or opens the Decision Case that covers it. City Analyst answers open signals, scenarios (with the settings the
  answer used), decisions and actions in the main app. Questions such as "What decisions were made for the Bronx?"
  list the Phase 5 decisions; "What if closing capacity for heat in Brooklyn increases by 20%?" runs the simulator.
* **Data:** the pages read the main app's data folder (`CITYSIGNAL_DATA_ROOT` / `CIVICPULSE_DATA_DIR`) and action
  database. The report is computed once per session and again when the data, Stage 3, Phase 4 or Phase 5 outputs
  change. Without saved Stage 3 scan files, the Stage 3 scans are run in memory (same code, up to the latest complete
  month) and the page says so.
* **Agents:** the app's *Full agent run* now ends with `--with-early-warning`, which saves the Early Warning report
  checked against the new decisions (`intelligence/early_warning_outputs/`).
* System/integration code: `system/intelligence_pages.py`; tests: `tests/test_intelligence_main_app.py`.

The rest of this document describes the features themselves. `citysignal_app.py` still works but is not required.

CitySignal covers **New York City only**. Since v4.1 the application (`citysignal_app.py`) has four sidebar
sections: Overview, **Intelligence** (tabs: Early warning, What-if simulator, City analyst), **Operations** (tabs:
Review queue, Action tracker, Impact tracking, Executive report) and Reviewers. The dashboards remain a separate
project (`../CitySignal_Dashboards`) and the application has no dashboard or Power BI section.

| Page | Purpose | Reads | Writes |
|---|---|---|---|
| Early warning | Unusual patterns and potential emerging problems, with their history | Stage 3 scans, monthly flow, request-level extracts, Phase 5, tracker (read-only) | Signal history file, only when a reviewer clicks *Build signal history* (new file per data version) |
| What-if simulator | Hypothetical decisions and their simulated outcomes | Monthly flow | Saved scenarios, only on *Save scenario* (`intelligence/saved_scenarios/<reviewer>.json`) |
| City analyst | Questions about the actual data | All of the above | Nothing |
| Impact tracking | What happened to the indicator an approved action addresses | Tracker (read-only), monthly data | Nothing |
| Executive report | PDF summary built from actual data (optional appendix of saved scenarios) | All of the above | The PDF the reviewer downloads |

Data sources, periods and the request-level rules are documented in **`DATA_PROVENANCE.md`**.

## Launch

```bash
# CitySignal application (from CitySignalAA)
python -m pip install -r requirements-approval.txt        # streamlit, reportlab (PDF), tzdata on Windows
python run_citysignal_action_agent.py                     # once, to fill the action tracker
python run_citysignal_action_review.py seed-team          # once
python -m intelligence.early_warning --history            # optional: build the signal history (about 30-60 s)
python -m streamlit run citysignal_app.py                 # http://localhost:8501

# Files from the command line (optional)
python -m intelligence.early_warning                       # Early warning report as files
python -m intelligence.report_pdf --out report.pdf         # Executive report; add --appendix --owner Aya

# Dashboards: a separate product (from CitySignal_Dashboards)
cd ../CitySignal_Dashboards
python -m pip install -r requirements.txt
python -m streamlit run dashboards_app.py --server.port 8502
```

**Database changes: none.** **New dependency:** `reportlab` (PDF only; the rest of the app runs without it).

## What changed in v4

### Dubai removed
`intelligence/cities.json` contains NYC only (the city key is kept so another city could be configured later).
The sidebar city selector, the Dubai explanation panel and the Dubai sentences in the dashboards were removed.
The City analyst declines questions about other cities without offering any figure. The Dubai **time zone**
display (times shown in Dubai and New York) is unchanged.

### Stage 3 incomplete-month correction (approved)
`ml/monitoring_metrics.load_frame` now drops a trailing month whose request count is under half the median of the
three months before it (found from the service-request extract), so the incomplete October 2026 never enters the
scans after the calendar month changes. Scans in November reproduce the published scans exactly (121/121 trend,
121/121 anomaly). No other Stage 3 logic changed.

### Early warning: signal history (`intelligence/signal_history.py`)
* The Stage 3 scans are re-run in memory with the data up to each month since January 2025 (same code, same
  thresholds) and the open-workload rule is applied to the flow up to each month. 21 months; 148 signals have at
  least one flagged month.
* Each signal shows a lifecycle label — **New**, **Recurring** (flagged before, then not, now again),
  **Persistent** (3+ consecutive months), **Resolved** — a 21-month timeline strip, its episodes with the
  classification and largest deviation, a comparison with the previous occurrence, and whether the deviation is
  strengthening or easing.
* **Phase 5 and actions**: the latest decision for the scope and its actions in the tracker, with buttons that open
  them.
* Request-level signals (possible repeat reports, ZIP concentrations) and combined signals have **no history**: there
  is no earlier request-level data, and none is invented.
* The history is reconstructed with today's data, so it is not a record of what was flagged at the time (stated on
  the page). It is saved as a new file per data version and never overwritten.

### What-if simulator
* **Baseline vs simulated scenario** side by side (both simulated from the same actual starting point).
* **Reset all settings**.
* **Which assumptions matter most**: one-at-a-time re-simulation of baseline demand (back-test band), baseline
  capacity (back-test spread of closures), the scenario lever at ×0.5/×1.5 and the start month, ranked by swing.
* **Downloads** (CSV, JSON): every row is marked *simulated baseline* or *simulated scenario*.
* **Saved scenarios** per reviewer, saved only on request, with created and last-modified dates (Dubai and New
  York); results are re-simulated from the current data and flagged when the data changed since saving.
* Every output keeps the label *Simulated estimate — not a forecast or a validated prediction*.

### City analyst
* **Suggested questions** grouped by topic (Trends, Workload, Decisions and actions, Signals, Satisfaction).
* **Follow-up context**: "and in Brooklyn?" or "what about satisfaction?" keep the service and borough of the
  previous question; the answer shows *Understood as …*, including what was kept.
* **References**: buttons open the signal in Early warning, the action in the Review queue or Action tracker, or the
  scope in the What-if simulator; Phase 5 evidence records open in place from the published evidence snapshot.
* **Satisfaction**: rates (≥ 30 responses) and the reasons dissatisfied respondents chose; "Other" and blank
  reasons are reported separately; reasons are not presented as causes.
* **Cannot answer** cards: what was asked, why it cannot be answered, what can be asked instead, which data would
  be needed.
* **Grounding**: with the local qwen3:8b, the model's wording is used only if it adds no number, no borough or
  service name and no causal wording ("because", "due to", "caused by" …) that the data-derived facts do not
  contain, and keeps at least one figure; otherwise the deterministic answer is shown.

### Recent activity map (`intelligence/activity_map.py`) — not shown in the app since v4.1
The page was removed from the navigation in v4.1 at your request; the module and its checks are kept unlinked so
the map can be reattached later. The PDF's request-level section is unaffected.

Density grid (default), individual requests (under 6,000), ZIP codes, possible repeat reports; filters by
service, borough and days; requests not mapped are counted and listed; daily chart with gaps. **ZIP circles are
placed at the average coordinates of that ZIP's requests — an approximate average request location, not a ZIP
boundary.** There is no base map or boundary file.

### Impact tracking (`intelligence/impact.py`)
* Only actions whose template targets a measured indicator are compared: investigate/monitor demand and plan
  capacity → new requests; review workload → open at month end; investigate delay → average resolution hours
  (mature months); review dissatisfaction → satisfied respondents (≥ 30 responses). Process actions are tracked
  by their completion evidence.
* Start = first move to *In progress*, else the approval date. Before = 3 complete months; after = 2–6 complete
  months. Expected = the simulator's seasonal method fitted only on data before the start.
* Ratings: *higher / lower than expected* or *within normal variation*, with the band calibrated on real past
  periods with no action so that about 20% of them fall outside it (placebo test: raw band 37–52% false alarms,
  calibrated 20%). Citywide context is shown alongside.
* States when a rating is not possible: *waiting for data*, *insufficient evidence*, *not started*, *cancelled*,
  *process action*.
* Every result carries: **"A change after an action is not evidence that the action caused it."**
* The Action tracker shows a small read-only Impact panel. No tracker workflow or database change.

### Executive report (`intelligence/report_pdf.py`)
Sections: 1 data coverage and periods; 2 key early-warning signals (with history); 3 service performance changes;
4 borough findings; 5 recent request-level activity (separate dataset); 6 Phase 5 decisions; 7 actions awaiting
approval; 8 approved and ongoing actions; 9 impact results; 10 data limitations and sources. Every figure has its
period and source.
**Appendix A** (off by default): only the reviewer's explicitly saved scenarios, re-simulated, with parameters,
baseline comparison, simulated outcomes, uncertainty range, assumptions, created/modified dates, on pages marked
*SIMULATED* in a yellow band. No scenario is generated automatically; with none saved the appendix says so.

## Supported, assumption-based, and needing more data

| Feature | Status |
|---|---|
| Dubai removal, NYC-only configuration | Fully supported |
| Signal history and lifecycle (monthly signals) | Supported; reconstructed with today's data (stated) |
| Signal history for request-level signals | Not possible: needs historical request-level extracts |
| Simulator comparison, reset, downloads, saved scenarios | Fully supported |
| Sensitivity ("which assumptions matter most") | Supported; one-at-a-time, not joint probabilities |
| Analyst references, follow-ups, cannot-answer, grounding | Fully supported for the question types listed |
| Recent activity map | Module kept, not shown in the app (v4.1) |
| Impact tracking | Method supported; all current approvals are *waiting for data* until two complete months after their start are loaded; association only, never causation |
| Executive PDF | Fully supported (needs reportlab) |

## Data that would unlock more
1. Historical request-level extracts (24+ months) — history for hotspots and repeat locations.
2. ZIP / borough boundary files and population — real boundaries and per-resident rates.
3. Staffing, crew or inspector capacity per month — replaces closures as the capacity proxy.
4. A priority/severity field — "high-priority first" simulation.
5. Comparison groups or planned rollout dates for actions — stronger impact designs than before/after.
