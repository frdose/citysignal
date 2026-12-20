# CitySignal

CitySignal is a decision-support system for New York City 311 service operations. It brings together public data
on service requests, resident satisfaction, budget and facilities. It then forecasts workload, spots emerging
problems, and drafts risk-tiered actions that city managers review and approve.

CitySignal only recommends. It records decisions and tracks their outcomes, but it never carries out an action on
its own: every HIGH-risk action needs a human decision.
<img width="960" height="540" alt="Screenshot 2026-12-20 154235" src="https://github.com/user-attachments/assets/0765be8b-af8e-479a-ba34-5808eaae9ec4" />
<img width="960" height="540" alt="Screenshot 2026-12-20 154303" src="https://github.com/user-attachments/assets/905ce09d-5f45-4288-845d-b62948e5e8df" />
<img width="584" height="339" alt="Screenshot 2026-12-20 153705" src="https://github.com/user-attachments/assets/b64e3581-67b4-450d-9e47-b9821d42ddc2" />



## What it does

The work runs in stages, each with its own folder:

| Stage | What happens | Folder |
|---|---|---|
| 1. Ingestion | Pulls data from [NYC Open Data](https://data.cityofnewyork.us) and updates it incrementally | `ingestion/` |
| 2. Data quality | Cleans and validates the data, reconciles it with the source, and reports issues | `cleaning/`, `agent/` |
| 3. Forecasting and monitoring | Forecasts demand and resolution time, and flags trends and anomalies | `ml/` |
| 4. Problem detection | Turns signals into problem cases for each agency, service and borough | `problem_detection/` |
| 5. Decision agent | Investigates each case, explains it, assigns risk and priority, and recommends actions | `decision_agent/` |
| 5b. Action agent | Turns decisions into trackable actions and routes them for approval by risk level | `action_agent/` |
| Verification | Checks the outputs of every stage | `verification_agent/` |
| Intelligence | Early warning, a what-if simulator and a City Analyst that answers questions about the data | `intelligence/` |

The agents exchange messages through a small message bus (`agent_bus/`). They use a local language model through
[Ollama](https://ollama.com), so no cloud API key is needed.

### The application

A Streamlit app brings everything together for managers:

- **Overview:** key figures and the most urgent early warnings
- **Problem cases and decision cases:** what was detected, and why it matters
- **Review queue:** approve, modify, reject or defer recommended actions
- **Action tracker and outcome monitoring:** owners, due dates, progress, and what happened afterwards
- **Early warning, what-if simulator and City Analyst**
- **Executive report:** a PDF summary built from the real data

Everyone signs in with an email address and a password. What a person can approve depends on their role:

- **Strategic managers** decide HIGH-risk and escalation actions.
- **Tactical managers** decide MEDIUM-risk actions.
- **Operational managers** decide LOW-risk actions and update progress.
- **Viewers** can only read.

## Data

The data covers **New York City only**, from January 2024 to September 2026. Five NYC Open Data datasets are used:

| Dataset | ID |
|---|---|
| 311 service requests | `erm2-nwe9` |
| 311 resolution satisfaction | `5ijn-vbdv` |
| 311 customer satisfaction | `kizp-4dfk` |
| Expense budget | `mwzb-yiwb` |
| Facilities | `ji82-xba5` |

[DATA_PROVENANCE.md](DATA_PROVENANCE.md) explains where every figure comes from and which periods it covers.

The data folder is **not part of this repository** because it is too large. The app looks for it at
`../CitySignal_Data` (one level above this folder). To use another location, set `CIVICPULSE_DATA_DIR`.

## Getting started

### Requirements

- Windows, with **Python 3.13**
- [Ollama](https://ollama.com), for the agents only. After installing it, download the models once:
  ```powershell
  ollama pull qwen3:8b
  ollama pull qwen2.5:7b
  ```
- Optional: an [NYC Open Data app token](https://data.cityofnewyork.us/profile/edit/developer_settings), saved as
  `NYC_APP_TOKEN` in a `.env` file. Downloads work without one but are slower.

### Run the app

Double-click **`system/Run CitySignal.bat`**. The first time, it sets up its own Python environment and installs
what it needs, which takes a few minutes. After that, it opens straight away at <http://localhost:8501>.

To run it by hand instead:

```powershell
cd system
py -m venv .venv
.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
py -m streamlit run app.py
```

### First sign-in

A fresh install has no accounts yet. Before you start the app for the first time, set the email address the first
administrator will sign in with:

```powershell
$env:CITYSIGNAL_ADMIN_EMAIL = "you@example.com"
```

In the app, open **Reviewers** and choose **Add the CitySignal team**. Then sign in with that email address, and
create a password when the app asks for one. Sign-in is remembered in this browser for up to 30 days, or until you
sign out, your password is changed/reset, or your account is deactivated. Administrators can add the other
reviewers from the same page.

To link an email address later from the command line:

```powershell
python run_citysignal_action_review.py set-email <name> --email <address> --actor <administrator>
```

### Run the pipeline

Run these from this folder:

```powershell
python run_citysignal_pipeline.py                   # ingestion and data-quality checks
python run_citysignal_forecasting_pipepline.py      # forecasting (see ml/README.md)
python run_citysignal_trend_anomaly_detection.py    # trends and anomalies
python run_citysignal_agents.py                     # problem detection and decision agents
python run_citysignal_operations.py check           # approval routing and email readiness
```

Most of these scripts list their options with `--help`.

Successful ingestion, forecasting, trend/anomaly, problem-detection, decision, action-agent and verification runs
automatically sync their data and generated outputs into `CitySignal_Data/citysignal.db` (or the path set by
`CITYSIGNAL_DB`). The sync is incremental: unchanged files are skipped, structured CSV outputs become queryable
tables, JSON/text reports are stored in `documents`, and other artifacts are tracked in `files`. If a supported
output cannot be imported, the runner reports the database error instead of silently leaving the DB stale. To
import existing outputs without rerunning a stage, use `python run_citysignal_database_import.py`.

The app uses this same database for action reviews, progress updates, reviewer settings and sign-in records, as
well as locally recorded cases and outcome follow-ups. On first use, existing records are copied from
`action_agent/action_tracking.db` and `citysignal_prototype.db`; those original files are left untouched. Set
`CITYSIGNAL_DB` to move the shared database location. `CITYSIGNAL_ACTION_DB` remains available as an explicit
override for isolated deployments and tests.

### Email approvals (optional)

Managers can approve actions by replying to an email. To set this up, copy `gmail.env.example` to `gmail.env` and
fill it in. Keep the OAuth files outside the project folder. `gmail.env` is git-ignored.

## Tests

```powershell
python -m unittest discover -s tests -t .
```

## Project layout

```
action_agent/        Stage 5b: actions, approval UI, action tracker, email approvals
agent/               Data-quality agent
agent_bus/           Messages between agents
analysis/            Exploratory analysis
cleaning/            Data cleaning
config/              Pipeline settings
database/            Imports outputs into one SQLite database
decision_agent/      Stage 5: decision agent and its outputs
ingestion/           Stage 1: NYC Open Data download, processing and validation
intelligence/        Early warning, what-if simulator, City Analyst
ml/                  Stage 3: forecasting, trend and anomaly detection
newsletter/          "Good Morning, New York!" daily newsletter site
problem_detection/   Stage 4: problem detection and its outputs
system/              The main Streamlit application
tests/               Unit and integration tests
verification_agent/  Checks the outputs of every stage
```

## More documentation

- [INTELLIGENCE_FEATURES.md](INTELLIGENCE_FEATURES.md): the early warning, simulator and City Analyst features
- [DATA_PROVENANCE.md](DATA_PROVENANCE.md): data sources, periods and rules
- [ml/README.md](ml/README.md): forecasting
- [newsletter/README.md](newsletter/README.md): the newsletter site
- [system/README.md](system/README.md): the application
