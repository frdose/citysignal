# CitySignal Phase 5b — Action Agent and Human Approval

> **Update — Intelligence Operations.** Proposed actions are now also checked for budget, facilities and resources, approved automatically only when every condition of the risk-based policy is verified (never for HIGH risk), and managers can decide by Gmail. Approval requests are emailed to authorised managers; interventions in city services are still never executed. See [OPERATIONS.md](OPERATIONS.md).

Stage 5 is now complete end to end:

```
Phase 4 problems.json ─▶ Phase 5 Decision Agent ─▶ decisions.json (published, read-only)
                                                        │
                                       Phase 5b Action Agent (deterministic)
                                                        │
             action_outputs/<run>/  actions.json · actions.csv · review_queue.csv · report.md · acceptance.json · agent.log
                                                        │
                                           action_tracking.db  (SQLite)
                                                        │
              Human Approval app (Streamlit) / review CLI ── approve · modify · reject · defer (comment required)
                                                        │
                   status tracking PENDING → IN_PROGRESS → COMPLETED / BLOCKED / CANCELLED
                                                        │
                      audit trail · escalations · Power BI tables (Stage 6)
```

**The agent proposes, a manager decides, and then the agent does its own analysis tasks.** People carry
out everything else. Approving an action never deploys a crew, moves a budget or changes an agency system:
real-world execution stays disabled in the Phase 5 contract, the Phase 5b output and database `CHECK`
constraints (`execution_status = 'not_configured'`, `execution_enabled = 0`, `notification_sent = 0`).

### Actions the agent carries out itself

| Action | What the agent does | When |
|---|---|---|
| `refresh_metric` | Asks the Monitoring or Forecasting agent for newer evidence, then checks that it is recent enough | After approval |
| `refresh_rerun` | Runs Problem Detection, the Decision Agent and the Action Agent again for that case only | After approval, once every evidence refresh of the same decision is completed |
| `recheck_kpis` | Scans the indicators again and runs the decision again | After approval, on the re-check date |
| `monitor_watch` | The same, for a signal being watched | On the re-check date |

A re-run explains only the approved case with the AI model (`--group-id`); the rules still assess every group.

All other actions (assign an owner, plan capacity, investigate, review, escalate) are done by people.

```
python .\run_citysignal_execute_actions.py --dry-run         # what is ready, and what the rest is waiting for
python .\run_citysignal_execute_actions.py                   # do everything that is approved and due
python .\run_citysignal_execute_actions.py --retry-blocked   # also try blocked actions again
python .\run_citysignal_execute_actions.py --every 60        # keep checking every 60 minutes
```

**Starting.** Approving an action in the app, by Gmail reply or with `run_citysignal_action_review.py review` starts
the agent at once when the action is ready (`agent_launcher.start_after_approval`). If the agent is busy, it takes
the new action right after its current work. Re-checks and watches wait for their date; start them with the button
under **Agent work** in the Action Tracker, or keep `--every 60` running. `"start_on_approval": false` in
`execution_config.json`, or `CITYSIGNAL_AGENT_AUTOSTART=off`, switches the automatic start off.

**Progress and results.** The Action Tracker and Outcome Monitoring show the current step, refreshed every 3 seconds
(from `execution_outputs/progress.json`). Finished work is listed in Outcome Monitoring under **Work Carried Out by
the Agent**, each with two downloads: a report (the
agent's explanation, the newest figures month by month, the new decision and the next step) and a ZIP of all files. Approved actions on the
Decision Case page open in the Action Tracker, and finished ones open from there in Outcome Monitoring. If the computer stops during a run, the next run records that attempt as interrupted and starts again.

**Approval rules.** `ActionStore.start_agent_execution()` is the only way an action can start. It reads the audit
tables, not just the action's status:

* MEDIUM and HIGH risk: a recorded approval by a manager whose role is high enough. No exceptions.
* LOW risk: the automatic policy approval is enough, only if its record shows that every check passed.
* Not started: rejected, deferred or replaced actions, actions a manager reworded, and actions a manager has
  already taken over.
* New decisions create new *proposed* actions. They go through the same approval again.

**Results.** Each attempt is added to `agent_executions`, a table that cannot be edited or deleted: who approved
it, when it started, how it ended and which reports it produced. A failed attempt can be tried again after 24 hours,
up to 3 times, then marked Blocked and escalated to a manager. Reports are saved in
`action_agent/execution_outputs/<run>/`, apart from the full pipeline runs. The Verification Agent checks that
every action the agent started was allowed and approved beforehand.

**Settings** are in `execution_config.json`. They can switch tasks off but cannot add new kinds.
`metrics_not_updated` lists data the agent does not download: people update the resolution survey
data with `python -m ingestion.refresh_resolution_satisfaction`. Until then, a survey action whose evidence is too
old ends as Blocked, with that reason; afterwards use `--retry-blocked`.
Service request data is downloaded only when its evidence is over the age limit.

---

## 1. How it connects to the Decision Agent

| | |
|---|---|
| **Input** | A published Phase 5 `decision_agent/decision_outputs/<run>/decisions.json`. The newest valid run is chosen by its own `generated_at_utc`, or pass `--phase5-file`. |
| **Validation** | Phase 5 schema 1.0; `completed` runs must have passed their own acceptance checks; `partial` needs `--allow-partial-input`. Every decision must be permitted by its own `allowed_decisions`, cite known evidence, match its problem scope, and keep execution unconfigured. The file is hashed before and after the run. |
| **Never re-run** | Phase 5b does not call the Decision Agent or Qwen. Re-running Phase 5 elsewhere gives different results (source paths in the published run are absolute paths on the original machine, and signals age past their freshness limits), so the published file is the record. |
| **Reused code** | `ContractError`, `read_json`, `utc_time`, `unique_index`, `atomic_json`, `within`, `OUTCOMES` imported from `decision_agent/decision_agent.py`, unmodified. `CORE_SERVICES` from `config/project_scope.py`. |
| **Preserved context** | Each action carries `decision_id`, `problem_id`, `phase5_run_id`, the decision, risk level, evidence quality, the Decision Agent's review role and its review-priority rank. |

### Decision → actions

The Action Agent never upgrades a decision, risk level or evidence gate.

| Phase 5 decision | Proposed actions | Who approves |
|---|---|---|
| `ESCALATE_FOR_REVIEW` (HIGH, current evidence) | Escalation brief; one investigation per signal; accountable owner; KPI re-check | Strategic manager |
| `INVESTIGATE` | One investigation per signal (+ open-workload review when month-end open requests are rising); accountable owner; KPI re-check | Decision's review role (operational manager unless HIGH) |
| `MONITOR` (LOW) | Watch-list item with re-check date — no intervention | Operational manager |
| `REFRESH_EVIDENCE` | Refresh each stale signal; re-run Phase 4/5 for the scope. HIGH risk is **not** escalated (Decision Agent policy: historical evidence cannot justify escalation) | Strategic manager if HIGH, otherwise operational |
| `REVIEW_EVIDENCE` | Resolve the listed blocking reasons (quoted verbatim) | Operational manager (strategic if HIGH) |
| No decision (`agent_status` not_run / failed) | "Complete the Phase 5 decision" only — no operational action | as above |

Investigation types by signal: request volume → *verify the demand increase*; forecast demand pressure →
*review capacity plan against forecast*; resolution time → *investigate longer resolution times*;
resolution satisfaction → *review dissatisfaction reasons*; citywide customer satisfaction (citywide scope
only) → *review call-center experience*. Each quotes the real numbers from the decision's evidence snapshot,
for example: *"Requests were 546, 526 and 376 from Jul 2026 to Sep 2026, 67.5% to 103.6% above the expected
level …"* and adds a service-specific check for the five core services.

Project guardrails are carried into the text and limitations: demand increases are pressure, not proven
failure; forecasts are estimates; survey months with fewer than 30 responses are flagged; citywide
call-center results are never attributed to a service; Decision Agent reasoning is marked unverified.

### Priority

`priority_score = decision + risk + evidence quality + action category + min(signal_score, 8)`,
banded **P1 ≥ 80, P2 ≥ 60, P3 ≥ 40, P4**. Ties are broken by the Decision Agent's `review_priority_rank`.
Each band sets a suggested due date (3 / 7 / 14 / 30 days) and a review deadline (2 / 5 / 10 / 20 days).
All weights live in `action_config.json`; like the Decision Agent's policy, they are provisional screening
rules to validate with managers.

### Results on the published run `2026-10-27_160256_phase5_a2d05802`

11 decisions → 29 actions, acceptance **pass**:
6 INVESTIGATE (MEDIUM) → 20 actions (P2); 4 REFRESH_EVIDENCE → 8 actions (two HIGH cases → P2, strategic
approval, explicitly not escalated; two MEDIUM → P3); 1 MONITOR (LOW) → 1 watch-list action (P4).
The published run contains no `ESCALATE_FOR_REVIEW` decision; that path is tested with a decision produced
by the Decision Agent's own tool loop (see Tests).

---

## 2. Human-in-the-Loop approval

### Roles

| Role | Can do |
|---|---|
| `viewer` | Read only |
| `operational_manager` | Decide actions whose required role is operational; update status |
| `strategic_manager` | Decide every action; **required for every HIGH-risk action and every escalation** |

The required role is the strictest of: the configured default, the Decision Agent's `review_role`,
HIGH risk → strategic, escalation → strategic. The configuration cannot lower the HIGH-risk rule.
Reviewers are registered in the database (Reviewers page, `seed-team` or `add-reviewer`). In this prototype
the person reviewing is chosen in the sidebar; Stage 6 should bind it to the organisation's sign-in.

**The CitySignal team** (`seed-team`, or the button on the Reviewers page):

| Reviewer | Role | Identity colour | Administrator |
|---|---|---|---|
| Aya | Strategic manager | Baby pink `#F8C8DC` | Yes |
| Rana | Strategic manager | Baby blue `#BFE0F7` | Yes |
| Asiya | Operational manager | Lilac purple `#D9C7F2` | No |
| Frdose | Operational manager | Pastel green `#C6EBC9` | No |

Making Aya and Rana the administrators is an assumption; change it on the Reviewers page or with
`set-admin`. **Administrators** add reviewers, change roles, grant or remove administrator rights,
deactivate reviewers and change anyone's colour. While no administrator exists (first-time setup) anyone
may add reviewers; after that every change needs an administrator, and the last active administrator
cannot be removed or deactivated. Every change is recorded in the append-only `reviewer_events` table.

**Identity colours** are only for people (avatars, names in history). They are never used for risk or
status. New reviewers get the next unused pastel from a fixed palette (the four team colours are reserved),
then generated pastels; colours are unique, stored in the database and can be changed by the reviewer
themselves or an administrator.

All of these rules are enforced in `ActionStore` (the database layer), not only hidden in the screens.

### Review decisions

| Decision | Result | Notes |
|---|---|---|
| APPROVE | `APPROVED`, status `PENDING` | Optional owner and due date (defaults to the suggested due date) |
| MODIFY | `APPROVED_MODIFIED`, status `PENDING` | Must change the title or description; original wording kept in the audit record |
| REJECT | `REJECTED` | Final |
| DEFER | `DEFERRED` | Returns to the queue; optional revisit date (not in the past) |

A **comment is mandatory for every decision**. Decisions are final once approved, modified or rejected; a
second decision on the same action is refused (each review runs in one transaction with a conditional
update, so two reviewers cannot both decide the same action).

### Status tracking (approved actions only)

```
PENDING ─▶ IN_PROGRESS ─▶ COMPLETED
   │            │  ▲
   │            ▼  │
   ├────────▶ BLOCKED ─▶ CANCELLED
   └──────────────────▶ CANCELLED / COMPLETED
```
A note is required for COMPLETED, BLOCKED and CANCELLED. Viewers cannot change status.

### Escalations (recorded, never sent)

* `DECISION_ESCALATION` — created on import for every escalation action (to strategic manager).
* `ACTION_BLOCKED` — created when an action is set to BLOCKED (to strategic manager if HIGH risk).
* `REVIEW_OVERDUE` — HIGH-risk or P1 actions still awaiting review after their review deadline
  (`escalations` command). Each is recorded once.

Escalation records are kept in the database and exports; since the v4.1 navigation the application has no
escalation screen (UI change only — the logic above is unchanged).

### Audit trail

`action_reviews` stores reviewer name, reviewer role, required role, risk level, decision, previous and
resulting state, comment, original and modified wording, owner, due date, deferral date and UTC timestamp.
`action_status_events` stores every status change with actor, role, note and timestamp. Both tables and
`escalations` are **append-only**: database triggers reject any UPDATE or DELETE. `reviewer_events`
(reviewer registrations, role, colour, administrator and active changes) is append-only too. The audit trail is
read from the command line (`python run_citysignal_action_review.py audit`) and the Power BI export; the
application has no audit screen since the v4.1 navigation (records and triggers unchanged).

### Times: Dubai and New York

All timestamps are stored in UTC. The app and the command-line tool show them in **Dubai (Asia/Dubai,
GST, UTC+4)** and **New York (America/New_York, EST/EDT)**, e.g. `31 Oct 2026, 19:40 Dubai · 11:40 New York
(EDT)`; the audit CSV download has UTC, Dubai and New York columns. Deadlines are dates: they are shown as
the end of that day in Dubai (23:59 GST) with the same moment in New York, e.g. `5 Nov 2026 · 23:59 Dubai /
14:59 New York (EST)`. New York daylight saving time comes from the IANA time zone database (`zoneinfo`; on
Windows the `tzdata` package in `requirements-approval.txt`). Without it, built-in rules for these two zones
are used; tests check they agree with the IANA database.

---

## 3. Running it

From `CitySignalAA` (tested with Python 3.13). The Action Agent and tracker need only the standard library.

```bash
# 1. Propose actions from the newest published Phase 5 run (also creates/updates action_tracking.db)
python run_citysignal_action_agent.py
#    options: --phase5-file <decisions.json>  --db <path>  --no-db  --allow-partial-input  --as-of <ISO time>

# 2. Install and open the CitySignal application (approval pages included)
python -m pip install -r requirements-approval.txt
python -m streamlit run citysignal_app.py                   # CITYSIGNAL_ACTION_DB=<path> to use another DB
#    action_agent/approval_app.py still works and opens the same application

# 3. Register the team (or use the Reviewers page in the app)
python run_citysignal_action_review.py seed-team
python run_citysignal_action_review.py add-reviewer --name "Lina" --role operational_manager --actor Aya
python run_citysignal_action_review.py set-role Lina --role strategic_manager --actor Aya
python run_citysignal_action_review.py set-color Lina --color "#FFD9BE" --actor Lina
python run_citysignal_action_review.py reviewers --all

# Command-line review (same rules as the app)
python run_citysignal_action_review.py queue
python run_citysignal_action_review.py review <action_id> --decision APPROVE --reviewer Aya --comment "..."
python run_citysignal_action_review.py status <action_id> --to IN_PROGRESS --actor Aya --note "..."
python run_citysignal_action_review.py audit
python run_citysignal_action_review.py export-powerbi

# Whole chain (Phase 4 → 5 → 5b); without --with-actions the chain behaves exactly as before
python run_citysignal_agents.py --with-actions
```
VS Code tasks were added for the Action Agent, the approval app, the Power BI export, the Phase 5b tests
and the full chain (`Phase 5b: …`, `Agents: Phase 4, Phase 5 and Phase 5b actions`).

### The approval app

Navy, yellow and charcoal, in **Light and Dark** mode. The theme is switched with the sun / moon icons at the
top right of every page (tooltips on hover) and remembered per reviewer (table `ui_preferences`). Text uses the
standard size (15 px body at 100 % zoom); there is no text-size control. Risk
colours are the same in both themes: HIGH red, MEDIUM amber, LOW green. Priority (P1–P4) is shown as a
separate neutral chip, never as a risk colour.

**Navigation (v4.1).** The sidebar has four sections:

| Section | Horizontal tabs |
|---|---|
| Overview | — |
| Intelligence | Early warning · What-if simulator · City analyst (see `INTELLIGENCE_FEATURES.md`) |
| Operations | **Review queue** (default) · Action tracker · Impact tracking · Executive report |
| Reviewers | — (time-zone and database information at the bottom) |

Only the selected tab is drawn. Filters, selections, sliders and unsaved decision drafts are remembered while
another tab is open; approvals, progress, saved scenarios and analyst conversations are stored as before. Links
inside the app (for example from the City analyst to a signal or an action) open the right section and tab.
The intelligence tabs read the tracker in SQLite read-only mode. The **Action tracker** shows a read-only *Impact*
panel for approved actions; the tracker workflow, statuses and database schema are unchanged.

* **Overview** — eight indicators computed from the tracking database (total proposed, awaiting review,
  HIGH-risk, approved, overdue reviews, in progress, completed, blocked); the actions that most need a
  decision; risk mix of the queue; reviewers and their decisions today.
* **Review queue** — search and filters (risk, priority, decision type, agency, borough, awaiting/deferred,
  "only actions I can decide"); the selected action as a management brief:
  A title · B executive summary · C detected problem (observed and verified vs AI reasoning, unverified) ·
  D evidence tables and charts, one per evidence ID, with source, period, unit, derived values labelled and
  "why it matters" · E what the evidence shows (confirmed / interpretation / not verified / not available) ·
  F why this action is recommended (policy and priority points) · G operational steps · H expected outcome ·
  I how success is measured (what, how, expected result, date, evidence of completion) · J limitations ·
  K proposed follow-up (responsible department — people are never invented — approver role, deadlines,
  documentation, escalation conditions). Beside it, the decision panel: Approve / Modify / Reject / Defer,
  comment (required), acknowledgement of what approval means, **Review and confirm** then a confirmation
  step with **Back**. Reviewers whose role is insufficient, and viewers, see why the decision is locked.
* **Action tracker** — views for all approved, not started, in progress, blocked, completed, cancelled,
  approved with changes, rejected and deferred; filter by reviewer and risk; original vs final wording for
  modified actions; decision, reviewer, comment, owner, due date, completion evidence; progress updates.
* Removed screens (v4.1, UI only): Escalations, Audit trail, Settings and Recent activity. Their records and
  functions remain in the database, the command-line tool and the Power BI export
  (`python run_citysignal_action_review.py audit | escalations | export-powerbi`).
* **Reviewers** — team table with identity colours; administrators add reviewers, change roles,
  administrator rights, active status and colours; other reviewers can change their own colour; change
  history; time-zone reference, database location and the last upgrade backup.

The app only reads and writes `action_tracking.db` through `ActionStore`. Screens are functions in
`approval_ui.py` taking `(st, store)`, so they can be embedded in a Stage 6 Streamlit portal
(`render_review_queue`, `render_tracker`, `render_audit`, … or `render_app`).

---

## 4. Outputs and Stage 6 / Power BI

Per run, `action_agent/action_outputs/<run_id>/`:

| File | Content |
|---|---|
| `actions.json` | Full structured output: input provenance and hashes, decision summaries, actions, acceptance |
| `actions.csv` | One row per action, stable columns, for Power BI |
| `review_queue.csv` | Ranked review queue |
| `report.md` | Readable report |
| `acceptance.json` | Integration checks (coverage, links, gates preserved, escalation only from ESCALATE, operational actions only from sufficient evidence, HIGH → strategic approval, all awaiting review, execution unconfigured, input unchanged) |
| `agent.log` | Run log |

Tracking database `action_agent/action_tracking.db` — tables `action_runs`, `decisions`, `actions`,
`reviewers`, `action_reviews`, `action_status_events`, `escalations`; views:

* `v_action_dashboard` — one row per action with current review and implementation status, owner, dates,
  approver, decision context (agency, complaint type, borough, decision, risk, quality), escalation count.
* `v_action_audit` — unified audit stream (reviews, status changes, escalations).

`export-powerbi` (or the app button) writes UTF-8 CSVs to `action_agent/powerbi_exports/`:
`fact_actions.csv`, `dim_decisions.csv`, `fact_action_reviews.csv`, `fact_status_events.csv`,
`fact_escalations.csv`, `fact_audit_trail.csv`, `dim_action_runs.csv`, `dim_reviewers.csv` (name, role,
colour, administrator, active), `fact_reviewer_events.csv`. `actions.csv` has a new last column,
`executive_summary`; existing columns are unchanged.

Each action in `actions.json` now has a `detail` object (the management brief above) and the tracking
database stores it in `actions.detail_json`.
Join keys: `action_id`, `decision_key`/`decision_id`, `problem_id`, `phase5_run_id`.
Power BI can also read the views directly through an SQLite ODBC driver.

Re-running the Action Agent on the same Phase 5 run does not duplicate actions or touch existing reviews
(action IDs are deterministic). A newer Phase 5 run for the same scope marks older decisions
`superseded_by_phase5_run`; the app warns reviewers but does not change past decisions.

---

## 5. Configuration (`action_config.json`)

Roles and approval rules, priority weights and bands, due/review/re-check days, survey sample guard (≥ 30,
cannot be lowered), service-specific checks for the five core services, and all action wording as templates
with placeholders. Invalid configuration stops the run. Wording and weights are provisional and should be
reviewed with managers.

---

## 6. Tests

```bash
python -m unittest discover -s tests -p "test_action_*.py"     # Phase 5b (100 tests)
python -m unittest discover -s tests -p "test*.py"             # everything in tests/ (132 tests)
```

* `test_action_agent.py` (24) — the published run end to end: planning, real numbers in the text, gates
  preserved, ranking, determinism, acceptance, Decision-Agent-generated escalation case, CLI, chain.
* `test_action_detail.py` (10) — management brief for all 29 actions: required sections; every evidence ID
  traceable to the published snapshot and the problem; observed counts equal the evidence; derived expected
  levels and differences recomputed (Queens: 1,613 / 1,312 / 1,116, total +1,853 = reported excess);
  September-only spike wording; observed/interpretation/unverified/missing separation; DOT forecast models
  disagreeing (7,510 vs 4,829); percentages withheld on small bases; survey guard; no invented people.
* `test_action_review.py` (26) — review rules, roles, append-only audit, escalations, exports, review CLI.
* `test_action_store_v2.py` (13) — upgrade of a real v1 database (backup made once, every record kept,
  re-import adds detail without changing reviewed wording, audit still append-only); team roles and colours;
  distinct auto-assigned colours that persist; colour permissions and uniqueness; administrator-only
  reviewer management; last-administrator protection; role rules in the database layer (viewer read-only,
  HIGH needs strategic); theme and text-size persistence; KPI figures against SQL counts; risk badges.
* `test_action_timefmt.py` (5) — Dubai and New York display, US daylight-saving boundaries, built-in rules
  vs IANA database every 7 hours over 2025–2027, deadline convention.
* `test_action_approval_ui.py` (22) — 18 screen tests through a recording Streamlit stand-in (sections A–K,
  KPI cards, confirm/back flow, comment and acknowledgement required, HIGH-risk lock, viewer lock, modify /
  reject / defer, filters, tracker and blocked-action escalation record, the four sections and their tabs,
  remembered selections when switching tabs, removed screens with records intact, reviewer administration,
  colours, icon theme toggle and its persistence, every page for every role, no writes outside the tracker), a
  launch test simulating `streamlit run`, and 3 tests that run the real app with Streamlit's `AppTest`
  (skipped automatically when Streamlit is not installed).

## 7. Known limitations

* Action wording, service checks, priority weights and deadlines are provisional and unvalidated by managers.
* Reviewer identity is selected in the app; there is no authentication in this prototype, so the
  administrator and role rules protect against mistakes, not against someone choosing another name.
* Aya and Rana as administrators is an assumption.
* The design was checked as static renders of the screen HTML and with the Streamlit stand-in; the real
  Streamlit rendering (widget styling, column layout) must be checked on a machine with Streamlit.
* Power BI consumption of the CSVs/views has not been built or tested (Stage 6).
* Optional Qwen assistance (choosing/ordering from the generated actions) is a possible later enhancement.
