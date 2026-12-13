# CivicPulse AI — Final Extraction Plan

## 1. Final Scope

### Years
- 2022
- 2023
- 2024
- 2025
- 2026 (partial/current year)
### Final Analysis Period

- 2024 — Complete historical year
- 2025 — Complete historical year
- 2026 — Current / partial monitoring year

The detailed record-level analysis focuses on 2024–2026.

Earlier years (2022–2023) are not included in the main detailed extraction.
If a longer historical baseline is later required for forecasting, they may
be retrieved as aggregated historical data rather than full record-level data.
Development Period: 2024–2026, with 2026 currently partial during system development.
Final Project Dataset: The data will be refreshed before the final evaluation in early 2027 so that 2024–2026 represents the final historical analysis period.

### Agencies and Complaint Types

1. NYPD — Illegal Parking
2. HPD — Heat/Hot Water
3. DSNY — Missed Collection
4. DOT — Street Condition
5. DPR — Damaged Tree

### Geographic Scope
- Bronx
- Brooklyn
- Manhattan
- Queens
- Staten Island

---

## 2. Dataset #1 — 311 Service Requests

Role:
Operational Evidence

Main analysis dimensions:
- Agency
- Complaint Type
- Created Date
- Closed Date
- Status
- Borough
- Descriptor
- Location / geographic fields

Derived variables to create later:
- Year
- Month
- Resolution Duration
- Request Volume
- Open / Closed indicators

Purpose:
- Monitor service demand
- Detect unusual increases
- Analyze resolution performance
- Identify geographic hotspots
- Support forecasting and anomaly detection
### Final Selected Fields

- unique_key
- created_date
- closed_date
- agency
- agency_name
- complaint_type
- descriptor
- location_type
- incident_zip
- status
- due_date
- resolution_description
- resolution_action_updated_date
- borough
- open_data_channel_type
- latitude
- longitude

---

## 3. Dataset #3 — Resolution Satisfaction Survey

Role:
Service Resolution Customer Experience Evidence

Main analysis dimensions:
- Agency
- Complaint Type
- Descriptor
- Borough
- Year
- Month
- Overall Satisfaction
- Dissatisfaction Reason
- Resolution Description

Purpose:
- Measure customer satisfaction
- Identify dissatisfaction patterns
- Compare customer experience across services
- Support investigation of detected service problems
### Final Selected Fields

- unique_key
- agency
- agency_name
- complaint_type
- descriptor
- borough
- resolution_description
- year
- month
- overall_satisfaction
- dissatisfaction_reason
---

## 4. Integration Strategy

The datasets will NOT be joined at individual-record level.

They will be integrated using compatible aggregate dimensions such as:

Agency + Complaint Type + Year + Borough

Service Requests:
Operational Evidence

Resolution Satisfaction:
Customer Experience Evidence

These evidence sources will later be combined at the Decision Agent level.

---

## 5. Next Steps

Final Extraction
↓
Full Data Quality Assessment
↓
Cleaning & Preparation
↓
EDA
↓
Problem Definition
↓
ML / Analytics Tools
↓
AI Agents
