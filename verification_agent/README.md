# Verification agent

Independent checks that every stage did its work correctly and accurately.
Every check is deterministic Python; the verifier never edits another stage's
outputs.

```powershell
python .\run_citysignal_verification.py                 # all stages
python .\run_citysignal_verification.py --stages decision action
python .\run_citysignal_verification.py --no-replay     # skip re-running the scan and Phase 4
python .\run_citysignal_verification.py --explain       # add a Qwen summary (numbers checked)
python .\run_citysignal_agents.py --verify              # as the last step of the agent chain
```

Output: `verification_agent/verification_outputs/<run-id>/report.md`,
`checks.csv`, `verification.json`. Exit code 0 = PASS/WARN, 2 = FAIL.

## How it checks

1. **Recompute**: rebuild figures from their inputs and compare (training
   history from the source CSV, holdout MAE, closure rates, multi-level sums,
   Decision risk policy, Action approval roles).
2. **Replay**: rerun deterministic steps on the current inputs (trend and anomaly
   scan, Problem Detection) and compare. If the inputs changed since the stage ran,
   differences are reported as "out of date", not as errors.
3. **Re-read**: every CSV row cited as Phase 4 evidence is read again from its
   file and compared field by field.
4. **Integrity**: SHA-256 of every input a stage recorded. Line-ending-only
   differences (files copied between Mac and Windows) are told apart from changed content.
5. **Grounding**: every number an LLM wrote (Phase 4 interpretations, Phase 5
   rationales, action texts, scan summaries) must appear in that case's evidence.
6. **Rules**: selection = lowest validation MAE; beats naive baselines; only
   allowed decisions; required evidence cited; no real-world execution; tasks
   done by the agent were allowed and approved before they started; approvals by a
   senior-enough role with a review row, or automatically for LOW risk with every
   rule passed in the decision log; legal status transitions; overdue
   HIGH/P1 reviews escalated; survey months under 30 responses never judged.
7. **Lineage and freshness**: each stage ran after the outputs it depends on,
   used the newest upstream report, and is recent.

## Stages and responsible agents

| Stage | Checks | Failures go to |
| --- | --- | --- |
| Processed data | columns, unique keys, valid counts/rates, continuity, partial months, backlog vs aggregate | all |
| Forecasting | files, months, intervals, history vs source, selection rule, baselines, holdout recompute, expiry, registries, multi-level sums, model study | forecasting_agent |
| Monitoring | complete runs, every flagged group reported and none invented, survey minimum, replay, freshness, summary grounding | monitoring_agent |
| Problem Detection | contract, acceptance, sources exist and unchanged, cited rows re-read, primary ML evidence, interpretation grounding, replay | problem_detection_agent |
| Decision | input hash, newest input, policy replay, allowed decisions, required evidence, no execution, rationale grounding, refresh requests | decision_agent |
| Action + review | input hash, links, risk/decision match, role replay, no execution, citations, text grounding, tracking-database audit | action_agent |
| Message board | stale requests, linked replies, failed requests, outputs exist | all |
| Lineage | stage order and age | all |

A crash inside any check is itself recorded as a failure, so nothing passes silently.
