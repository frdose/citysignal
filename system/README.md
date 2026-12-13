# CitySignal Prototype System

A working prototype for **Stage 4 + Stage 5 + Human Approval + Action Tracking + Outcome Monitoring**.

## Technology
- Python
- Streamlit
- SQLite
- Pandas

For this prototype, you do **not** need to build a separate HTML/CSS frontend.

## Run on Windows
Open PowerShell inside this folder and run:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
py -m streamlit run app.py
```

The app usually opens at:

```text
http://localhost:8501
```

## What the prototype includes
1. **Overview** – project workflow and status cards.
2. **Problem Cases** – Stage 4 detected problems.
3. **Decision Case** – Stage 5 investigates, explains, prioritizes, assigns risk, and recommends actions.
4. **Human Manager Review** – Approve / Modify / Reject.
5. **Action Tracker** – stores owners, due dates, status, and implementation notes.
6. **Outcome Monitoring** – stores follow-up KPIs after management action.
7. **Early Warning** – unusual patterns and potential emerging problems, with evidence, attention levels, decision
   coverage and signal history. The Overview shows the most urgent warnings and the sidebar shows how many need
   investigation.
8. **What-If Simulator** – adjust capacity or demand, compare the scenario with the baseline and saved scenarios,
   with an uncertainty range.
9. **City Analyst** – questions about the data, decisions and what-if scenarios, answered with figures and sources.

See `../INTELLIGENCE_FEATURES.md` for details.

## Existing CitySignal data
By default the app checks:

```text
D:\CitySignal_Data
```

The prototype currently detects important existing files there. The next integration step is to automatically create Problem Cases from Stage 4 output and to attach Fardous's forecasting / anomaly evidence to each case.

## Important project boundary
This prototype is a real working **decision-support and action-management system**, but it does not execute NYC government operations.

It can really:
- create cases
- generate a decision recommendation
- save manager decisions
- create trackable action records
- update implementation status
- save outcome observations

It does not:
- deploy crews
- move real budgets
- modify NYC agency systems
- execute real-world government actions automatically

Those remain human/government responsibilities.
