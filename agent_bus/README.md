# Agent message board

The agents still hand their main outputs to each other as files
(`forecasts.csv` -> `problems.json` -> `decisions.json` -> `actions.json`). The
message board (`agent_bus/agent_messages.sqlite3`) carries what files cannot: an
agent asking another for something, the answer, and what happened afterwards.

| Topic | From -> to | What it carries |
| --- | --- | --- |
| `forecast_refresh` | Decision -> Forecasting (reply back) | "The forecast for this group expired; refresh it." |
| `trend_rescan` | Decision -> Monitoring (reply back) | "The trend evidence is stale; rescan." |
| `action_review` | Human reviewer -> all | A manager approved / modified / rejected / deferred an action. |
| `action_status` | Human reviewer -> all | An approved action moved (in progress, completed, blocked ...). |
| `verification` | Verification -> responsible agent | A check that agent's output failed. |

How each agent uses it:

- **Decision agent (Phase 5)**: `inspect_case` shows the case's message history
  (as data, never instructions). New tool `request_evidence_refresh` (after
  `assess_risk`, max 2 per case). When the policy only allows `REFRESH_EVIDENCE`,
  the request is posted automatically, so it never depends on the LLM.
- **Forecasting / Monitoring agents**: `python run_citysignal_agent_requests.py`
  answers open requests: a forecast for the requested group (automatic model
  selection, no LLM, no registry change; saved as an `agent-request` run that
  Problem Detection reads next time) or one deterministic trend & anomaly scan.
- **Problem Detection (Phase 4)**: attaches each case's history as `coordination`
  and adds a limitation when an action for the group is already approved or a
  refresh is still pending.
- **Action tracking**: review decisions and status changes in the dashboard,
  approval app and review CLI (real database only) are broadcast as outcomes.
- **Verification agent**: posts failed checks to the agent responsible.

Rules: fixed lists of agents, topics and message kinds; one open request per
agent/topic/case (repeats return the open one); payloads are JSON up to 16 KB;
only a request's recipient can answer it; every message is kept (audit log).
`CITYSIGNAL_AGENT_BUS=off` disables it; agents take `--no-agent-bus`.

```powershell
python .\run_citysignal_agents.py --answer-requests --with-actions --verify
python .\run_citysignal_agent_requests.py --dry-run
```
