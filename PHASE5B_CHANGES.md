# Phase 5b (Action Agent + Human Approval) — change summary

Date: 31 October 2026. Base: `CitySignal P4P5` code package.
Full documentation: `action_agent/ACTION_AGENT.md`.

## Not modified

The Decision Agent (`decision_agent/decision_agent.py`, `decision_config.json`,
`run_citysignal_decision_agent.py`), its published outputs, Phase 4, ML code, configuration, data and all
existing tests are byte-identical to the base package (checked by SHA-256 over every file).

## Modified (2 files, backward compatible)

| File | Change |
|---|---|
| `run_citysignal_agents.py` | New optional `--with-actions` flag / `with_actions=False` parameter. After a completed (non-diagnostic) Phase 5 run, runs the Action Agent on exactly the new `decisions.json`. Without the flag the chain behaves as before; the 3 existing chain tests pass unchanged. |
| `.vscode/tasks.json` | 5 tasks appended: Phase 5b action agent, approval app, Power BI export, Phase 5b tests, full chain with actions. Existing 8 tasks unchanged. |

## Created

| File | Purpose |
|---|---|
| `action_agent/__init__.py` | Package marker |
| `action_agent/action_agent.py` | Deterministic Action Agent: Phase 5 contract validation, evidence-based action planning, prioritisation, approval-role rules, acceptance checks, publishing, CLI |
| `action_agent/action_config.json` | Approval roles, priority weights and bands, deadlines, service-specific checks, action wording templates |
| `action_agent/action_store.py` | SQLite tracker and Human-in-the-Loop service: import, reviewers and roles, approve/modify/reject/defer, status tracking, escalations, audit trail, Power BI exports; database-enforced safeguards |
| `action_agent/approval_ui.py` | Modular Streamlit screens (review queue, tracker, escalations, audit trail, reviewers) |
| `action_agent/approval_app.py` | Streamlit entry point: `streamlit run action_agent/approval_app.py` |
| `action_agent/ACTION_AGENT.md` | Documentation |
| `action_agent/action_outputs/2026-10-31_153307_phase5b_62213c03/` | Sample run on the published Phase 5 decisions (29 actions, acceptance pass). Generated in the development environment, so its provenance paths are not your local paths; re-run to regenerate. |
| `run_citysignal_action_agent.py` | Runner for the Action Agent |
| `run_citysignal_action_review.py` | Command-line review, status, audit, escalation and export tool |
| `requirements-approval.txt` | `streamlit>=1.39,<2.0` for the approval app |
| `tests/action_test_support.py` | Shared fixtures (published data, Decision-Agent-generated escalation case, rules-only run, Streamlit stand-in) |
| `tests/test_action_agent.py` | 24 tests |
| `tests/test_action_review.py` | 26 tests |
| `tests/test_action_approval_ui.py` | 11 tests (2 need Streamlit installed) |

Created at runtime (not shipped): `action_agent/action_tracking.db`, `action_agent/powerbi_exports/`.

## Test results (development environment, Python 3.13.18, 31 Oct 2026)

| Suite | Before | After |
|---|---|---|
| `tests/test_problem_detection.py` | 11 OK | 11 OK |
| `tests/test_decision_agent.py` | 18 OK | 18 OK |
| `tests/test_agent_integration.py` | 3 OK | 3 OK |
| `tests/test_action_*.py` (new) | — | 61: 59 OK, 2 skipped |
| **All of `tests/`** | **32 OK** | **93: 91 OK, 2 skipped** |
| Root `test_agent_tools.py`, `test_data_quality_pipeline.py`, `test_update_preservation.py` | not runnable | not runnable |

* The 2 skipped tests run the real Streamlit app with `AppTest`; Streamlit could not be installed in the
  development environment (package index unreachable). Run them locally after
  `pip install -r requirements-approval.txt`.
* The three root-level tests need the `ollama` Python package, which was not installed there; they fail to
  import identically on the original and updated code and are unrelated to Phase 5b.

---

# Version 2 — operational redesign (1 November 2026)

Professional review interface, management-ready action briefs, reviewer identities and administrators,
Dubai and New York times. The Decision Agent, its outputs, the risk policy, the approval rules and the
stored status values are unchanged. Approval still never executes anything.

## Created

| File | Purpose |
|---|---|
| `action_agent/action_detail.py` | Builds the management brief for each action (executive summary, detected problem, evidence tables with derived values labelled, interpretation, why, steps, expected outcome, success measures, limitations, follow-up) only from the published evidence snapshot |
| `action_agent/timefmt.py` | UTC → Dubai (Asia/Dubai) and New York (America/New_York, with daylight saving) display; deadline convention |
| `action_agent/ui_theme.py` | Light and Dark design tokens (navy, yellow, charcoal; red/amber/green risk) and the app stylesheet |
| `action_agent/ui_components.py` | Escaped HTML components: KPI cards, badges, tables, evidence charts, brief sections, timeline |
| `action_agent/action_outputs/2026-10-31_201008_phase5b_f2c73691/` | New sample run with the briefs (the earlier sample run is kept) |
| `tests/test_action_detail.py` (10), `tests/test_action_store_v2.py` (13), `tests/test_action_timefmt.py` (5) | New tests |
| `tests/fixtures/action_tracking_v1.db` | A real version-1 tracking database used to test the upgrade |

## Modified

| File | Change |
|---|---|
| `action_agent/approval_ui.py` | Rewritten: Overview, Review queue, Action tracker, Escalations, Audit trail, Reviewers, Settings; Light/Dark toggle at the top; confirmation step; both time zones. Same public functions (`render_app`, `render_review_queue`, `render_tracker`, `render_audit`, `open_store`, …) |
| `action_agent/action_store.py` | Schema version 2 (additive upgrade, see below); reviewer colours, administrators, `reviewer_events`, `ui_preferences`; more filters and summary figures; two more Power BI tables. Review, status and escalation logic unchanged |
| `action_agent/action_agent.py` | Attaches the brief (`detail`) to each action; signal text uses the new evidence views; `actions.csv` gains a last column `executive_summary`; `report.md` shows the summary |
| `action_agent/action_config.json` | Action titles rewritten in plain management language (e.g. "Investigate the September spike in Damaged Tree requests in Queens"). Policy values unchanged |
| `run_citysignal_action_review.py` | `seed-team`, `set-role`, `set-color`, `set-admin`, `set-active`, `--actor` on `add-reviewer`; times in Dubai and New York |
| `requirements-approval.txt` | Adds `tzdata` on Windows only |
| `tests/action_test_support.py`, `tests/test_action_agent.py`, `tests/test_action_approval_ui.py` | Stand-in supports session state and colour picker; one wording assertion updated to the new text; UI tests rewritten for the new screens |
| `action_agent/ACTION_AGENT.md` | Updated documentation |

## Database upgrade (automatic, additive)

Opening an existing `action_tracking.db` with the new code:

1. **Backs it up first** with SQLite's backup API to
   `action_tracking.backup-before-v2-<UTC time>.db` next to it (never overwritten; made once).
2. Adds columns `actions.detail_json`, `reviewers.color`, `reviewers.is_admin`; adds tables
   `ui_preferences` and `reviewer_events` (append-only); records schema version 2.
3. Gives existing reviewers distinct colours. No row is deleted or rewritten.

Re-running the Action Agent afterwards adds the brief to every action. Actions that are still awaiting
review and have never been reviewed or edited also get the new titles and wording; reviewed actions keep
their wording exactly. Existing reviewers keep their roles; add the team with `seed-team` or the Reviewers
page. If the database has no administrator, the first administrator can be created by anyone (setup mode).

## Test results (development environment, Python 3.13.18, 1 Nov 2026)

| Suite | Result |
|---|---|
| Original tests (`test_problem_detection`, `test_decision_agent`, `test_agent_integration`) | 32 OK |
| `tests/test_action_*.py` | 100: 97 OK, 3 skipped |
| **All of `tests/`** | **132: 129 OK, 3 skipped, 0 failures** |

The 3 skipped tests run the real app with Streamlit's `AppTest` (approve through the confirmation step,
HIGH-risk lock, theme toggle and every page); Streamlit could not be installed in the development
environment. Run them on your machine. Visual checks were made on static renders of the screens in light
and dark mode, not inside a running Streamlit app.

## Launch

```bash
cd CitySignalAA
python -m pip install -r requirements-approval.txt
python run_citysignal_action_agent.py          # upgrades action_tracking.db (backup first) and adds the briefs
python run_citysignal_action_review.py seed-team
python -m streamlit run action_agent/approval_app.py
```

## For the teammate integrating Stage 6

* Data contract: `actions.json` (each action has `detail`), `actions.csv`, and the tracking database views
  `v_action_dashboard` / `v_action_audit`. Stored statuses are unchanged (PENDING_REVIEW, APPROVED,
  APPROVED_MODIFIED, REJECTED, DEFERRED; PENDING, IN_PROGRESS, COMPLETED, BLOCKED, CANCELLED); display labels
  ("Awaiting review", "Not started", …) exist only in `ui_components.py`.
* All writes go through `ActionStore`; it enforces roles, administrators, comments and transitions, so
  another front end gets the same rules.
* To embed the screens in a larger Streamlit app, call `render_app(st, store)` or a single page function
  (`render_overview(st, store, reviewer)`, `render_review_queue(...)`, …) after injecting
  `ui_theme.css(theme, text_size)`.
* Timestamps are UTC in the database; use `timefmt.both()` / `timefmt.deadline()` for display.
