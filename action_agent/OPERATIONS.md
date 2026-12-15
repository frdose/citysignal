# CitySignal Intelligence Operations — feasibility, risk-based approval and Gmail

This extends the Phase 5b Action Agent. It does not replace it: actions are still proposed by
`action_agent.py`, stored by `ActionStore` in `action_tracking.db`, and shown on the **Decision Case**
page of `system/app.py`. CitySignal still never changes a city service (approved analysis tasks can be done by the agent, see
[ACTION_AGENT.md](ACTION_AGENT.md)); it now also checks whether
each proposal can realistically be implemented, approves only verified low-risk actions automatically,
and lets managers decide by email.

```
Problem Detection → Decision Agent → Action Agent (proposed actions, unchanged)
        → Budget verification → Facilities verification → Resource verification → Feasibility
        → Alternative search (only when the budget is insufficient)
        → Risk-based approval decision
             ├─ Path A: every condition verified → Automatically Approved → audit record → Action Tracker
             └─ Path B: human decision needed → Gmail approval request
                       → manager decides in CitySignal or by email reply
                       → validated → ActionStore (same rules, same record) → audit → confirmation email
```

## 1. What is checked, and where the numbers come from

Every value carries a label: **Verified** (read from a dataset or published agent output),
**Calculated** (arithmetic on verified values), **Estimated** (manager-configured effort × a calculated
rate), **Manager input** (`operations_config.json`), **AI-generated** (Decision Agent reasoning, not
verified), **Agent rules**, or **Missing**.

| Check | Data used | What it can and cannot say |
|---|---|---|
| Budget | `CitySignal_Data/processed/budget/expense_budget_core_2024_2026_processed.csv` (NYC expense budget, current modified, latest fiscal year per agency) | Verified agency totals and budgeted positions; **calculated** personal-service cost per budgeted position. The dataset has **no intervention costs and no money reserved for interventions** (it is budget context, not spending), so the allocation must be entered by a manager. |
| Estimated cost | configured `effort_person_days` × (personal-service budget per position ÷ `working_days_per_year`) + configured `other_costs_usd` | Never guessed. If any input is missing the cost is "Missing" and the action cannot be approved automatically. Unknown other costs are never treated as zero. |
| Facilities | `processed/facilities/facilities_core_agency_borough_context.csv` (complete counts per agency and borough); optionally `facilities_processed.csv` (facility types) | Confirms an agency has facilities in the borough, or (with the full file) that a facility type exists there. Counts are not spare capacity. HPD is not in the facility mapping, so HPD facility requirements are "Missing". |
| Resources | configured `staff_days_available` per agency; budgeted positions (verified) as context | No staff, crew or equipment dataset exists in CitySignal_Data; availability must be entered by a manager. |
| Feasibility | the three checks | **Feasible**, **Feasible with conditions** (e.g. approved actions without a cost estimate, superseded decision), **Not currently feasible** (shortfall, missing facility, staff shortage), **Insufficient information**. |

Budget and staff already committed by approved actions of the same agency are subtracted, in priority
order, so two actions can never both spend the same remaining budget.

## 2. Alternatives when the budget is insufficient

Only options defined by managers are considered — the agent never invents an intervention or a cost:

* `variants` of the same template (cheaper ways to do the same thing), and
* `substitute_templates` that address **the same signal** (e.g. both address request volume) and the same
  category; monitoring can never replace an investigation.

Each candidate goes through the same budget, facilities and resource checks. Options without a cost,
options that are not cheaper, and options that drop a safety-critical requirement are rejected with the
reason shown. The cheapest feasible option is compared side by side with the original (cost, shortfall,
facilities, staff, feasibility, expected outcome, effectiveness, limitations). **An alternative is never
approved automatically**; the manager adopts it with *Modify* (in the app: "Use the cheaper alternative";
by email: `MODIFY - CASE-007 - Use the alternative`). If no suitable alternative exists, the case is
flagged for a human with the reasons.

## 3. Risk-based approval policy (`approval_policy` in `operations_config.json`)

| Risk | What happens | Gmail | Manager |
|---|---|---|---|
| **LOW** | Approved automatically **only when every essential check passes** (below). Recorded in the audit trail (`decision_log`, `action_assessments`) and shown in the Action Tracker as *Automatically Approved*. | **No email** | **None** - never in the pending queue |
| **MEDIUM** | Always a human decision, in the app **and** by Gmail. Feasibility, missing information and the recommendation are shown to help the decision. No configuration can make it automatic (`medium_risk.rules` must stay empty; the loader refuses rules). | Approval email | Pending queue |
| **HIGH** | Always a human decision (strategic manager). Shown **first** in every queue; email subject starts `HIGH RISK -`. Enforced again inside the database transaction. | Approval email, sent first | Pending queue, top |

Essential checks for LOW (all must pass, each recorded with its evidence):

1. LOW risk, template eligible (`low_risk.eligible_templates`: `["*"]` = any template not in `never_automatic_categories`; optional `max_cost_usd`);
2. the estimated cost is known and the budget is sufficient (a configured zero-cost action spends nothing);
3. required facilities are available (or none are required);
4. required staff time is available (or none is required);
5. feasibility is exactly *Feasible*;
6. no safety, policy or escalation condition (escalation, blocking evidence, evidence quality below `required_evidence_quality`, safety-critical intervention, superseded decision, an earlier manager review);
7. no missing information.

If any check fails or cannot be verified, a LOW action goes to a human like MEDIUM does. A risk label alone never approves anything.

**Missing information never silently blocks.** Only the inputs an action actually depends on are required. An
intervention configured as zero-cost (`effort_person_days: 0`, `other_costs_usd: 0`, with a `basis` explaining why)
needs no agency allocation, no staff-day cost and no working-days figure. Anything else still needs every input; what
is missing is listed by name on the case and in the email, and the action is routed to a manager.

## 4. Statuses

| Shown as | Stored as |
|---|---|
| Pending Approval | `review_status` PENDING_REVIEW |
| Automatically Approved | APPROVED with `approval_mode` AUTOMATIC |
| Human Approved | APPROVED with `approval_mode` HUMAN |
| Modified | APPROVED_MODIFIED |
| Rejected / Deferred | REJECTED / DEFERRED |
| In Progress / Completed (also Blocked, Cancelled) | implementation `status` |

## 5. Audit records (all append-only, enforced by database triggers)

* `decision_log` — case id, action id, previous and new review status and implementation status,
  decision type (AUTOMATIC / HUMAN), decision maker and role, channel (system / app / cli / gmail),
  timestamp, reason, changes (old → new wording for Modify), rules, source Gmail message id.
* `action_assessments` — every assessment (stored again only when something changed).
* `inbound_emails` — every processed email and its outcome, so no email is applied twice.
* `reviewer_contact_events` — changes to reviewers' email addresses.
* `notifications` — every email CitySignal queued or sent (one approval request per action and manager).
* Existing tables (`action_reviews`, `action_status_events`, …) are unchanged; human decisions are still
  written there too. Power BI exports add `fact_decision_log.csv` and `fact_action_assessments.csv`.

The first time the new code opens an existing `action_tracking.db` it makes a full backup
(`action_tracking.backup-before-operations-v1-<time>.db`) and only adds tables and two columns.

## 6. Gmail set-up (once)

1. **Google Cloud project**: <https://console.cloud.google.com> → create a project → *APIs & Services* →
   *Library* → enable **Gmail API**.
2. **OAuth consent screen**: User type *External*; add the Gmail account CitySignal will send from as a
   **Test user**. Scopes requested by CitySignal: `gmail.send` and `gmail.readonly` (it never deletes or
   modifies mail).
3. **Credentials** → *Create credentials* → *OAuth client ID* → application type **Desktop app** →
   download the JSON. Save it outside the project, e.g. `C:\Users\<you>\.citysignal\client_secret.json`.
4. In `CitySignalAA`, copy `gmail.env.example` to `gmail.env` and set `CITYSIGNAL_MANAGER_EMAILS` (your
   manager address) and `CITYSIGNAL_GMAIL_CLIENT_SECRET`. `gmail.env` is git-ignored.
5. Authorise (opens the browser; sign in with the sending account):
   `python run_citysignal_operations.py gmail-auth`
   The refresh token is stored in `%USERPROFILE%\.citysignal\gmail_token.json` (outside the project).
6. Link each manager's address to their reviewer (only linked, active reviewers can decide by email;
   role rules still apply, so HIGH-risk cases need a strategic manager's address):
   `python run_citysignal_action_review.py set-email Aya --email <manager address> --actor Aya`
7. Check: `python run_citysignal_operations.py check` → "Gmail: ready".

**Reply format** (first line of the reply; quoted text is ignored):
`APPROVE - CASE-001` · `REJECT - CASE-001 - Budget is insufficient` ·
`MODIFY - CASE-001 - Use a less expensive intervention` · `DEFER - CASE-001 - Wait until next month`
(any of `-`, `–`, `—` or `:`). REJECT, MODIFY and DEFER need a reason.

**Security**: a reply is applied only if the sender is in `CITYSIGNAL_MANAGER_EMAILS`, is linked to an
active reviewer whose role may decide that action, and Gmail authenticated the sender (DMARC or aligned
DKIM pass) — or it was sent from the connected account itself. Unknown or spoofed senders change
nothing, get no reply, and the managers receive a security alert. Unclear replies change nothing and get
a clarification request. Each Gmail message id and RFC Message-ID is processed once.

## 7. Running

```bash
python run_citysignal_operations.py check              # datasets, configuration gaps, Gmail readiness
python run_citysignal_operations.py assess             # assess, route, and email managers (if Gmail is ready)
python run_citysignal_operations.py assess --no-email
python run_citysignal_operations.py notify             # send approval emails that are due
python run_citysignal_operations.py poll               # process replies once
python run_citysignal_operations.py poll --every 120   # keep processing replies
python run_citysignal_operations.py history CASE-001   # full decision history of one case
python run_citysignal_agents.py --with-operations      # Phase 4 → 5 → 5b → operations
```

In the app (Decision Case page → *Feasibility, Budget & Approval Route*): **Assess feasibility and route
approvals**, **Send approval emails**, **Check Gmail for manager replies**. Approval emails link to
`<CITYSIGNAL_APP_URL>/?page=Decision+Case&case=CASE-001`, which opens that case.

## 8. Configuration you must complete

`python run_citysignal_operations.py check` lists every missing value. Zero-cost interventions (watch list, owner assignment, re-checks, data refresh and re-run, escalation brief) are already configured with the reason recorded in `basis`; they need nothing. Actions that need analyst effort (the investigations and reviews) show *Insufficient information* until the values below are supplied, and go to a manager meanwhile.

```json
"cost_basis": {"working_days_per_year": <your figure>},
"allocations": {"DSNY": {"intervention_budget_usd": <amount>, "staff_days_available": <days>,
                         "period_label": "FY2027 Q1", "source": "<who approved it>"}},
"interventions": {"investigate_demand": {"effort_person_days": <days>, "other_costs_usd": <0 or amount>,
                  "required_facilities": [], "expected_outcome": "...",
                  "variants": [{"variant_id": "desk_review", "title": "...", "description": "...",
                                "effort_person_days": <days>, "other_costs_usd": 0,
                                "required_facilities": [], "effectiveness_note": "...",
                                "limitations": ["..."], "meets_safety_requirements": true}]}}
```

## 9. Tests

```bash
python -m unittest discover -s tests -p "test_operations_*.py"   # 63 tests: 9 scenarios, UI, infrastructure
python -m unittest discover -s tests -p "test*.py"                # everything
```

`test_operations_scenarios.py` runs the nine acceptance scenarios on the real published actions;
`test_operations_app.py` executes the real `system/app.py` page by page with a Streamlit stand-in
(`tests/app_stub.py`); `test_operations_infra.py` checks the loader against the real datasets, upgrades a
copy of the real tracking database, and tests OAuth, token refresh and both command lines. Gmail is
tested against an in-memory Gmail API (`tests/operations_support.py`); costs and allocations in tests
are labelled test fixtures.

## 10. Known limitations

* No intervention cost, allocation or staff-availability data exists in the project: effort and other costs of the
  investigation templates, the per-agency intervention budget and staff days, and `working_days_per_year` must be
  entered by managers. Zero-cost templates are configured from their own published wording (see `basis`); a manager
  should confirm that classification.
* `facilities_processed.csv` (19 MB) is needed for facility-type requirements; without it only
  agency-in-borough requirements can be checked.
* Gmail was tested against an in-memory Gmail API, not live Google servers; the first real run on your
  machine (steps in section 6) is the live test. Browser rendering of the new panel uses the page's
  existing styles but should be checked once with `streamlit run app.py`.
* Reviewer identity in the app is still chosen in a selector (no sign-in), as before; email decisions
  are tied to authenticated sender addresses.
