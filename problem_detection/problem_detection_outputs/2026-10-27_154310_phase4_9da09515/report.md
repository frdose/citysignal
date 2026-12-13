# Phase 4 Problem Detection Results

Run: `2026-10-27_154310_phase4_9da09515`

Run status: **completed** | Cases: **11** | Qwen: **completed**

Verified facts are separate from generated interpretation. This report detects potential problems; Phase 5 decides priority and action.

## Requirement checks

| Check | Result |
| --- | --- |
| Saved trend/anomaly coverage | pass |
| Saved forecast coverage | pass |
| Evidence references resolve | pass |
| Selected source files unchanged | pass |
| Operational and customer evidence attached | pass |
| Local Qwen3 8B explanations completed | pass |
| Phase 5 handoff fields | pass |

## 1. complaint_type=DAMAGED TREE | borough_analysis=BRONX

request_volume: sustained_increase through 2026-09-01

**Signals**

- request_volume: **sustained_increase**, period `2026-09-01`.

**Risk indicators**

demand_pressure

**Evidence**

`e1` — ml_trend; source `s2`; locator `{"csv_line": 14}`

```json
{
  "latest_month": "2026-09-01",
  "recent_values": "[546.0, 526.0, 376.0]",
  "recent_counts": "[546, 526, 376]",
  "baseline_yoy_growth_pct": "7.2",
  "recent_yoy_growth_pct": "[79.6, 118.3, 91.8]",
  "recent_deviation_pct": "[67.5, 103.6, 78.9]",
  "recent_z_scores": "[2.16, 3.31, 2.52]",
  "excess_vs_expected_last_3_months": "654.0"
}
```

`e2` — operational; source `s4`; locator `{"csv_lines": [835, 863, 891]}`

```json
[
  {
    "month": "2026-07",
    "service_requests": 546.0,
    "closed_status_requests": 473.0,
    "valid_resolution_time_requests": 473.0,
    "avg_resolution_hours": 155.602
  },
  {
    "month": "2026-08",
    "service_requests": 526.0,
    "closed_status_requests": 435.0,
    "valid_resolution_time_requests": 435.0,
    "avg_resolution_hours": 90.297
  },
  {
    "month": "2026-09",
    "service_requests": 376.0,
    "closed_status_requests": 286.0,
    "valid_resolution_time_requests": 286.0,
    "avg_resolution_hours": 45.518
  }
]
```

`e3` — resolution_experience; source `s5`; locator `{"csv_lines": [745, 769, 795]}`

```json
[
  {
    "month": "2026-07",
    "survey_responses": 21.0,
    "satisfied_responses": 12.0,
    "dissatisfied_responses": 7.0,
    "avg_satisfaction_score": 3.3809999999999993,
    "satisfaction_rate_pct": 57.142857142857146
  },
  {
    "month": "2026-08",
    "survey_responses": 28.0,
    "satisfied_responses": 11.0,
    "dissatisfied_responses": 16.0,
    "avg_satisfaction_score": 2.643,
    "satisfaction_rate_pct": 39.285714285714285
  },
  {
    "month": "2026-09",
    "survey_responses": 9.0,
    "satisfied_responses": 5.0,
    "dissatisfied_responses": 3.0,
    "avg_satisfaction_score": 3.222,
    "satisfaction_rate_pct": 55.55555555555556
  }
]
```

`e4` — open_workload; source `s6`; locator `{"csv_lines": [236, 237, 238]}`

```json
[
  {
    "month": "2026-07",
    "open_backlog_month_end": 529.0
  },
  {
    "month": "2026-08",
    "open_backlog_month_end": 633.0
  },
  {
    "month": "2026-09",
    "open_backlog_month_end": 640.0
  }
]
```

**Qwen interpretation — unverified; review required**

The evidence indicates a sustained increase in service request volume for damaged tree complaints in the Bronx through 2026-09-01. The data shows a significant rise in the number of service requests, with the most recent month (2026-09) showing a lower volume compared to the previous months, but still higher than the baseline. The resolution experience data reveals a decline in customer satisfaction, with a notable drop in satisfaction rates in August 2026. The open workload data shows an increasing backlog, which may indicate operational delays. However, the data is limited by the observation periods and does not establish causality between the increased request volume and the operational or customer experience issues.

- The data does not establish a causal relationship between the increased request volume and the operational or customer experience issues.
- The observation periods for the different metrics (e.g., resolution experience, open workload) may not align, making it difficult to draw direct comparisons.
- The recent values and their deviations may be influenced by external factors not captured in the provided data.
**Limitations**

- Supporting tables retain their own periods; co-occurrence does not establish causality.

## 2. complaint_type=MISSED COLLECTION | borough_analysis=BROOKLYN

request_volume: sustained_increase through 2026-09-01

**Signals**

- request_volume: **sustained_increase**, period `2026-09-01`.

**Risk indicators**

demand_pressure

**Evidence**

`e5` — ml_trend; source `s2`; locator `{"csv_line": 33}`

```json
{
  "latest_month": "2026-09-01",
  "recent_values": "[1280.0, 1176.0, 1235.0]",
  "recent_counts": "[1280, 1176, 1235]",
  "baseline_yoy_growth_pct": "-27.4",
  "recent_yoy_growth_pct": "[-8.9, -16.4, 6.8]",
  "recent_deviation_pct": "[25.5, 15.1, 47.2]",
  "recent_z_scores": "[2.84, 1.69, 5.25]",
  "excess_vs_expected_last_3_months": "811.0"
}
```

`e6` — operational; source `s4`; locator `{"csv_lines": [842, 870, 898]}`

```json
[
  {
    "month": "2026-07",
    "service_requests": 1280.0,
    "closed_status_requests": 1280.0,
    "valid_resolution_time_requests": 1280.0,
    "avg_resolution_hours": 64.86
  },
  {
    "month": "2026-08",
    "service_requests": 1176.0,
    "closed_status_requests": 1176.0,
    "valid_resolution_time_requests": 1176.0,
    "avg_resolution_hours": 43.262
  },
  {
    "month": "2026-09",
    "service_requests": 1235.0,
    "closed_status_requests": 1130.0,
    "valid_resolution_time_requests": 1130.0,
    "avg_resolution_hours": 50.609
  }
]
```

`e7` — resolution_experience; source `s5`; locator `{"csv_lines": [751, 776, 801]}`

```json
[
  {
    "month": "2026-07",
    "survey_responses": 147.0,
    "satisfied_responses": 113.0,
    "dissatisfied_responses": 30.0,
    "avg_satisfaction_score": 4.041,
    "satisfaction_rate_pct": 76.87074829931973
  },
  {
    "month": "2026-08",
    "survey_responses": 154.0,
    "satisfied_responses": 124.0,
    "dissatisfied_responses": 27.0,
    "avg_satisfaction_score": 4.117,
    "satisfaction_rate_pct": 80.51948051948052
  },
  {
    "month": "2026-09",
    "survey_responses": 75.0,
    "satisfied_responses": 58.0,
    "dissatisfied_responses": 14.0,
    "avg_satisfaction_score": 4.08,
    "satisfaction_rate_pct": 77.33333333333333
  }
]
```

`e8` — open_workload; source `s6`; locator `{"csv_lines": [474, 475, 476]}`

```json
[
  {
    "month": "2026-07",
    "open_backlog_month_end": 80.0
  },
  {
    "month": "2026-08",
    "open_backlog_month_end": 62.0
  },
  {
    "month": "2026-09",
    "open_backlog_month_end": 105.0
  }
]
```

**Qwen interpretation — unverified; review required**

The evidence indicates a sustained increase in service request volume for the 'MISSED COLLECTION' complaint type in Brooklyn through 2026-09-01. The trend analysis (e5) shows a consistent rise in request volume, with recent values of 1280.0, 1176.0, and 1235.0. However, the data shows variability in the year-over-year growth rates and deviations, which may suggest fluctuating demand or reporting inconsistencies. The operational data (e6) reveals that while the number of service requests increased, the number of closed status requests and valid resolution time requests decreased in some months, indicating potential delays or unresolved issues. The resolution experience (e7) shows a mixed pattern in customer satisfaction, with a slight decline in satisfaction rates in September 2026. The open workload (e8) indicates an increase in the backlog at the end of September 2026, which may suggest operational strain. The uncertainty arises from the variability in the data, the lack of causality between the observed trends, and the differences in the observation periods across the evidence sources.

- The sustained increase in request volume is not fully supported by consistent year-over-year growth rates, which may indicate reporting inconsistencies or fluctuating demand.
- The operational data shows a decrease in closed status requests and valid resolution time requests, which may suggest delays or unresolved issues, but the exact cause is unclear.
- The resolution experience data shows a mixed pattern in customer satisfaction, with a decline in satisfaction rates in September 2026, which may be due to unresolved issues or other factors.
- The open workload data indicates an increase in the backlog at the end of September 2026, which may suggest operational strain, but the exact cause is unclear.
**Limitations**

- Supporting tables retain their own periods; co-occurrence does not establish causality.

## 3. complaint_type=HEAT/HOT WATER | borough_analysis=STATEN ISLAND

resolution_time: worsening_delay through 2026-07-01

**Signals**

- resolution_time: **worsening_delay**, period `2026-07-01`.

**Risk indicators**

operational_delay

**Evidence**

`e9` — ml_trend; source `s2`; locator `{"csv_line": 65}`

```json
{
  "latest_month": "2026-07-01",
  "recent_values": "[51.8, 51.2, 47.9]",
  "recent_counts": "[73, 68, 59]",
  "baseline_yoy_growth_pct": "-1.7",
  "recent_yoy_growth_pct": "[28.6, 55.8, 26.7]",
  "recent_deviation_pct": "[30.8, 58.6, 29.0]",
  "recent_z_scores": "[3.08, 5.86, 2.9]"
}
```

`e10` — operational; source `s4`; locator `{"csv_lines": [794, 822, 850]}`

```json
[
  {
    "month": "2026-05",
    "service_requests": 75.0,
    "closed_status_requests": 73.0,
    "valid_resolution_time_requests": 73.0,
    "avg_resolution_hours": 51.807
  },
  {
    "month": "2026-06",
    "service_requests": 69.0,
    "closed_status_requests": 68.0,
    "valid_resolution_time_requests": 68.0,
    "avg_resolution_hours": 51.188
  },
  {
    "month": "2026-07",
    "service_requests": 60.0,
    "closed_status_requests": 59.0,
    "valid_resolution_time_requests": 59.0,
    "avg_resolution_hours": 47.907
  }
]
```

`e11` — resolution_experience; source `s5`; locator `{"csv_lines": [684, 709, 734]}`

```json
[
  {
    "month": "2026-04",
    "survey_responses": 1.0,
    "satisfied_responses": 1.0,
    "dissatisfied_responses": 0.0,
    "avg_satisfaction_score": 5.0,
    "satisfaction_rate_pct": 100.0
  },
  {
    "month": "2026-05",
    "survey_responses": 4.0,
    "satisfied_responses": 3.0,
    "dissatisfied_responses": 1.0,
    "avg_satisfaction_score": 4.25,
    "satisfaction_rate_pct": 75.0
  },
  {
    "month": "2026-06",
    "survey_responses": 5.0,
    "satisfied_responses": 2.0,
    "dissatisfied_responses": 2.0,
    "avg_satisfaction_score": 3.0,
    "satisfaction_rate_pct": 40.0
  }
]
```

`e12` — open_workload; source `s6`; locator `{"csv_lines": [744, 745, 746]}`

```json
[
  {
    "month": "2026-05",
    "open_backlog_month_end": 122.0
  },
  {
    "month": "2026-06",
    "open_backlog_month_end": 124.0
  },
  {
    "month": "2026-07",
    "open_backlog_month_end": 119.0
  }
]
```

**Qwen interpretation — unverified; review required**

The case indicates a potential worsening delay in resolution time for heat/hot water complaints in Staten Island, based on the trend analysis (e9) and operational data (e10). The resolution time has decreased slightly over the last three months, but the recent deviation and z-scores suggest significant variation. The satisfaction rate has dropped sharply from 100% in April to 40% in June, indicating a deterioration in customer experience (e11). The open backlog has remained relatively stable, with minor fluctuations (e12). However, the evidence is limited by the age of the data and the lack of causality between the observed trends. The signal requires further review in Phase 5 to confirm current conditions and potential causality.

- The observation period is 118 days old, and the current persistence of the signal is unverified.
- The co-occurrence of trends does not establish causality between the variables.
**Limitations**

- Observation is 118 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.

## 4. complaint_type=ILLEGAL PARKING | borough_analysis=BRONX

resolution_time: worsening_delay through 2026-07-01; resolution_satisfaction: sustained_decline through 2026-08-01

**Signals**

- resolution_time: **worsening_delay**, period `2026-07-01`.
- resolution_satisfaction: **sustained_decline**, period `2026-08-01`.

**Risk indicators**

operational_delay, customer_experience_deterioration, multiple_signal_types

**Evidence**

`e13` — ml_trend; source `s2`; locator `{"csv_line": 67}`

```json
{
  "latest_month": "2026-07-01",
  "recent_values": "[2.9, 3.3, 3.7]",
  "recent_counts": "[8651, 8253, 7536]",
  "baseline_yoy_growth_pct": "-59.6",
  "recent_yoy_growth_pct": "[-42.8, -3.5, -20.9]",
  "recent_deviation_pct": "[41.7, 138.8, 95.7]",
  "recent_z_scores": "[4.17, 13.88, 9.57]"
}
```

`e14` — operational; source `s4`; locator `{"csv_lines": [795, 823, 851]}`

```json
[
  {
    "month": "2026-05",
    "service_requests": 8651.0,
    "closed_status_requests": 8651.0,
    "valid_resolution_time_requests": 8651.0,
    "avg_resolution_hours": 2.857
  },
  {
    "month": "2026-06",
    "service_requests": 8253.0,
    "closed_status_requests": 8253.0,
    "valid_resolution_time_requests": 8253.0,
    "avg_resolution_hours": 3.289
  },
  {
    "month": "2026-07",
    "service_requests": 7556.0,
    "closed_status_requests": 7536.0,
    "valid_resolution_time_requests": 7536.0,
    "avg_resolution_hours": 3.662
  }
]
```

`e15` — resolution_experience; source `s5`; locator `{"csv_lines": [710, 735, 759]}`

```json
[
  {
    "month": "2026-05",
    "survey_responses": 257.0,
    "satisfied_responses": 83.0,
    "dissatisfied_responses": 162.0,
    "avg_satisfaction_score": 2.385,
    "satisfaction_rate_pct": 32.295719844357976
  },
  {
    "month": "2026-06",
    "survey_responses": 180.0,
    "satisfied_responses": 47.0,
    "dissatisfied_responses": 126.0,
    "avg_satisfaction_score": 2.1,
    "satisfaction_rate_pct": 26.11111111111111
  },
  {
    "month": "2026-07",
    "survey_responses": 168.0,
    "satisfied_responses": 55.0,
    "dissatisfied_responses": 98.0,
    "avg_satisfaction_score": 2.458,
    "satisfaction_rate_pct": 32.73809523809524
  }
]
```

`e16` — open_workload; source `s6`; locator `{"csv_lines": [812, 813, 814]}`

```json
[
  {
    "month": "2026-05",
    "open_backlog_month_end": 59.0
  },
  {
    "month": "2026-06",
    "open_backlog_month_end": 41.0
  },
  {
    "month": "2026-07",
    "open_backlog_month_end": 56.0
  }
]
```

`e33` — ml_trend; source `s2`; locator `{"csv_line": 107}`

```json
{
  "latest_month": "2026-08-01",
  "recent_z_scores": "[-4.54, -2.65, -5.01]",
  "baseline_satisfied_pct": "42.9",
  "baseline_responses": "2914.0",
  "recent_satisfied_pct": "[26.1, 32.7, 28.6]",
  "recent_responses": "[180, 168, 301]",
  "recent_change_pp": "[-16.8, -10.1, -14.3]",
  "recent_pooled_change_pp": "-13.9",
  "last_6_vs_year_earlier_pp": "-2.5",
  "last_6_vs_year_earlier_z": "-1.43"
}
```

`e34` — operational; source `s4`; locator `{"csv_lines": [823, 851, 879]}`

```json
[
  {
    "month": "2026-06",
    "service_requests": 8253.0,
    "closed_status_requests": 8253.0,
    "valid_resolution_time_requests": 8253.0,
    "avg_resolution_hours": 3.289
  },
  {
    "month": "2026-07",
    "service_requests": 7556.0,
    "closed_status_requests": 7536.0,
    "valid_resolution_time_requests": 7536.0,
    "avg_resolution_hours": 3.662
  },
  {
    "month": "2026-08",
    "service_requests": 7732.0,
    "closed_status_requests": 7732.0,
    "valid_resolution_time_requests": 7732.0,
    "avg_resolution_hours": 3.363
  }
]
```

`e35` — resolution_experience; source `s5`; locator `{"csv_lines": [735, 759, 785]}`

```json
[
  {
    "month": "2026-06",
    "survey_responses": 180.0,
    "satisfied_responses": 47.0,
    "dissatisfied_responses": 126.0,
    "avg_satisfaction_score": 2.1,
    "satisfaction_rate_pct": 26.11111111111111
  },
  {
    "month": "2026-07",
    "survey_responses": 168.0,
    "satisfied_responses": 55.0,
    "dissatisfied_responses": 98.0,
    "avg_satisfaction_score": 2.458,
    "satisfaction_rate_pct": 32.73809523809524
  },
  {
    "month": "2026-08",
    "survey_responses": 301.0,
    "satisfied_responses": 86.0,
    "dissatisfied_responses": 207.0,
    "avg_satisfaction_score": 2.183,
    "satisfaction_rate_pct": 28.571428571428573
  }
]
```

`e36` — open_workload; source `s6`; locator `{"csv_lines": [813, 814, 815]}`

```json
[
  {
    "month": "2026-06",
    "open_backlog_month_end": 41.0
  },
  {
    "month": "2026-07",
    "open_backlog_month_end": 56.0
  },
  {
    "month": "2026-08",
    "open_backlog_month_end": 44.0
  }
]
```

**Qwen interpretation — unverified; review required**

The data indicates a worsening delay in resolution time for ILLEGAL PARKING complaints in the BRONX borough, with resolution times increasing from 2.857 hours in May 2026 to 3.662 hours in July 2026. This trend is accompanied by a sustained decline in resolution satisfaction, with satisfaction rates dropping from 32.3% in May 2026 to 26.1% in June 2026, and then fluctuating to 28.6% in August 2026. The open backlog for these complaints also shows variability, with a peak in July 2026. However, the data is limited by its age and the lack of verification for current persistence, and co-occurrence does not establish causality.

- The observation period is 118 days old, and the current persistence of the signals is unverified.
- The co-occurrence of trends does not establish causality between the worsening delay and the sustained decline in satisfaction.
**Limitations**

- Observation is 118 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.

## 5. complaint_type=ILLEGAL PARKING | borough_analysis=MANHATTAN

resolution_time: worsening_delay through 2026-07-01; resolution_satisfaction: sustained_decline through 2026-08-01

**Signals**

- resolution_time: **worsening_delay**, period `2026-07-01`.
- resolution_satisfaction: **sustained_decline**, period `2026-08-01`.

**Risk indicators**

operational_delay, customer_experience_deterioration, multiple_signal_types

**Evidence**

`e17` — ml_trend; source `s2`; locator `{"csv_line": 69}`

```json
{
  "latest_month": "2026-07-01",
  "recent_values": "[2.0, 1.9, 1.8]",
  "recent_counts": "[7128, 6779, 5902]",
  "baseline_yoy_growth_pct": "-26.1",
  "recent_yoy_growth_pct": "[0.2, 21.2, 9.3]",
  "recent_deviation_pct": "[35.7, 64.0, 47.9]",
  "recent_z_scores": "[2.43, 4.36, 3.26]"
}
```

`e18` — operational; source `s4`; locator `{"csv_lines": [797, 825, 853]}`

```json
[
  {
    "month": "2026-05",
    "service_requests": 7128.0,
    "closed_status_requests": 7128.0,
    "valid_resolution_time_requests": 7128.0,
    "avg_resolution_hours": 2.016
  },
  {
    "month": "2026-06",
    "service_requests": 6779.0,
    "closed_status_requests": 6779.0,
    "valid_resolution_time_requests": 6779.0,
    "avg_resolution_hours": 1.895
  },
  {
    "month": "2026-07",
    "service_requests": 5909.0,
    "closed_status_requests": 5902.0,
    "valid_resolution_time_requests": 5902.0,
    "avg_resolution_hours": 1.8180000000000003
  }
]
```

`e19` — resolution_experience; source `s5`; locator `{"csv_lines": [712, 737, 761]}`

```json
[
  {
    "month": "2026-05",
    "survey_responses": 387.0,
    "satisfied_responses": 119.0,
    "dissatisfied_responses": 257.0,
    "avg_satisfaction_score": 2.289,
    "satisfaction_rate_pct": 30.74935400516796
  },
  {
    "month": "2026-06",
    "survey_responses": 275.0,
    "satisfied_responses": 68.0,
    "dissatisfied_responses": 203.0,
    "avg_satisfaction_score": 2.044,
    "satisfaction_rate_pct": 24.727272727272727
  },
  {
    "month": "2026-07",
    "survey_responses": 208.0,
    "satisfied_responses": 42.0,
    "dissatisfied_responses": 161.0,
    "avg_satisfaction_score": 1.87,
    "satisfaction_rate_pct": 20.192307692307693
  }
]
```

`e20` — open_workload; source `s6`; locator `{"csv_lines": [880, 881, 882]}`

```json
[
  {
    "month": "2026-05",
    "open_backlog_month_end": 32.0
  },
  {
    "month": "2026-06",
    "open_backlog_month_end": 4.0
  },
  {
    "month": "2026-07",
    "open_backlog_month_end": 31.0
  }
]
```

`e37` — ml_trend; source `s2`; locator `{"csv_line": 109}`

```json
{
  "latest_month": "2026-08-01",
  "recent_z_scores": "[-4.79, -5.51, -8.64]",
  "baseline_satisfied_pct": "38.8",
  "baseline_responses": "3580.0",
  "recent_satisfied_pct": "[24.7, 20.2, 17.9]",
  "recent_responses": "[275, 208, 407]",
  "recent_change_pp": "[-14.1, -18.6, -20.9]",
  "recent_pooled_change_pp": "-18.2",
  "last_6_vs_year_earlier_pp": "-12.6",
  "last_6_vs_year_earlier_z": "-8.11"
}
```

`e38` — operational; source `s4`; locator `{"csv_lines": [825, 853, 881]}`

```json
[
  {
    "month": "2026-06",
    "service_requests": 6779.0,
    "closed_status_requests": 6779.0,
    "valid_resolution_time_requests": 6779.0,
    "avg_resolution_hours": 1.895
  },
  {
    "month": "2026-07",
    "service_requests": 5909.0,
    "closed_status_requests": 5902.0,
    "valid_resolution_time_requests": 5902.0,
    "avg_resolution_hours": 1.8180000000000003
  },
  {
    "month": "2026-08",
    "service_requests": 6118.0,
    "closed_status_requests": 6118.0,
    "valid_resolution_time_requests": 6118.0,
    "avg_resolution_hours": 4.48
  }
]
```

`e39` — resolution_experience; source `s5`; locator `{"csv_lines": [737, 761, 787]}`

```json
[
  {
    "month": "2026-06",
    "survey_responses": 275.0,
    "satisfied_responses": 68.0,
    "dissatisfied_responses": 203.0,
    "avg_satisfaction_score": 2.044,
    "satisfaction_rate_pct": 24.727272727272727
  },
  {
    "month": "2026-07",
    "survey_responses": 208.0,
    "satisfied_responses": 42.0,
    "dissatisfied_responses": 161.0,
    "avg_satisfaction_score": 1.87,
    "satisfaction_rate_pct": 20.192307692307693
  },
  {
    "month": "2026-08",
    "survey_responses": 407.0,
    "satisfied_responses": 73.0,
    "dissatisfied_responses": 329.0,
    "avg_satisfaction_score": 1.7590000000000001,
    "satisfaction_rate_pct": 17.936117936117935
  }
]
```

`e40` — open_workload; source `s6`; locator `{"csv_lines": [881, 882, 883]}`

```json
[
  {
    "month": "2026-06",
    "open_backlog_month_end": 4.0
  },
  {
    "month": "2026-07",
    "open_backlog_month_end": 31.0
  },
  {
    "month": "2026-08",
    "open_backlog_month_end": 52.0
  }
]
```

**Qwen interpretation — unverified; review required**

The data indicates a worsening delay in resolution time for illegal parking complaints in Manhattan, with resolution times decreasing from 2.016 hours in May 2026 to 1.818 hours in July 2026. However, the resolution satisfaction rate has shown a sustained decline, dropping from 30.75% in May 2026 to 20.19% in July 2026, and further to 17.94% in August 2026. The open backlog has fluctuated, with a notable increase in August 2026. The data is limited by its age and the lack of causality between observed trends. The resolution time and satisfaction metrics are reported for different periods, which may affect the interpretation of the trends.

- The observation period is 118 days old, and the current persistence of the trends is unverified.
- The supporting tables retain their own periods, and co-occurrence does not establish causality.
**Limitations**

- Observation is 118 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.

## 6. complaint_type=ILLEGAL PARKING | borough_analysis=QUEENS

resolution_time: worsening_delay through 2026-07-01

**Signals**

- resolution_time: **worsening_delay**, period `2026-07-01`.

**Risk indicators**

operational_delay

**Evidence**

`e21` — ml_trend; source `s2`; locator `{"csv_line": 70}`

```json
{
  "latest_month": "2026-07-01",
  "recent_values": "[3.2, 3.5, 3.0]",
  "recent_counts": "[16999, 17842, 16132]",
  "baseline_yoy_growth_pct": "-32.1",
  "recent_yoy_growth_pct": "[6.8, 42.6, -9.8]",
  "recent_deviation_pct": "[57.2, 110.0, 32.8]",
  "recent_z_scores": "[5.72, 11.0, 3.28]"
}
```

`e22` — operational; source `s4`; locator `{"csv_lines": [798, 826, 854]}`

```json
[
  {
    "month": "2026-05",
    "service_requests": 16999.0,
    "closed_status_requests": 16999.0,
    "valid_resolution_time_requests": 16999.0,
    "avg_resolution_hours": 3.185
  },
  {
    "month": "2026-06",
    "service_requests": 17842.0,
    "closed_status_requests": 17842.0,
    "valid_resolution_time_requests": 17842.0,
    "avg_resolution_hours": 3.507
  },
  {
    "month": "2026-07",
    "service_requests": 16183.0,
    "closed_status_requests": 16132.0,
    "valid_resolution_time_requests": 16132.0,
    "avg_resolution_hours": 3.011
  }
]
```

`e23` — resolution_experience; source `s5`; locator `{"csv_lines": [713, 738, 762]}`

```json
[
  {
    "month": "2026-05",
    "survey_responses": 2083.0,
    "satisfied_responses": 218.0,
    "dissatisfied_responses": 1850.0,
    "avg_satisfaction_score": 1.426,
    "satisfaction_rate_pct": 10.465674507921268
  },
  {
    "month": "2026-06",
    "survey_responses": 1393.0,
    "satisfied_responses": 127.0,
    "dissatisfied_responses": 1256.0,
    "avg_satisfaction_score": 1.375,
    "satisfaction_rate_pct": 9.117013639626705
  },
  {
    "month": "2026-07",
    "survey_responses": 999.0,
    "satisfied_responses": 140.0,
    "dissatisfied_responses": 846.0,
    "avg_satisfaction_score": 1.576,
    "satisfaction_rate_pct": 14.014014014014014
  }
]
```

`e24` — open_workload; source `s6`; locator `{"csv_lines": [914, 915, 916]}`

```json
[
  {
    "month": "2026-05",
    "open_backlog_month_end": 193.0
  },
  {
    "month": "2026-06",
    "open_backlog_month_end": 84.0
  },
  {
    "month": "2026-07",
    "open_backlog_month_end": 112.0
  }
]
```

**Qwen interpretation — unverified; review required**

The evidence indicates a pattern of worsening resolution delays for ILLEGAL PARKING complaints in QUEENS, with resolution times increasing from 3.185 hours in May 2026 to 3.507 hours in June 2026, and then slightly decreasing to 3.011 hours in July 2026. However, the data is limited to a 118-day observation period, and the trends are based on historical data, which may not reflect current conditions. The satisfaction rates for resolution experience have fluctuated, with a notable increase in July 2026, but the overall trend is unclear. The open backlog has also shown variability, with a decrease in June 2026 followed by an increase in July 2026. These observations suggest uncertainty in the current state of resolution delays and customer satisfaction, and further analysis is required to determine the true nature of the issue.

- The observation period is 118 days old, and the current persistence of the signal is unverified.
- The data is based on historical trends, and co-occurrence does not establish causality.
- The resolution time trends show variability, with recent values indicating a potential worsening delay, but the data is not consistent across months.
**Limitations**

- Observation is 118 days old; historical signal, current persistence unverified
- Supporting tables retain their own periods; co-occurrence does not establish causality.

## 7. complaint_type=ILLEGAL PARKING

resolution_satisfaction: sustained_decline through 2026-08-01

**Signals**

- resolution_satisfaction: **sustained_decline**, period `2026-08-01`.

**Risk indicators**

customer_experience_deterioration

**Evidence**

`e25` — ml_trend; source `s2`; locator `{"csv_line": 87}`

```json
{
  "latest_month": "2026-08-01",
  "recent_z_scores": "[-7.14, -2.94, -13.27]",
  "baseline_satisfied_pct": "17.4",
  "baseline_responses": "49382.0",
  "recent_satisfied_pct": "[12.6, 15.3, 10.6]",
  "recent_responses": "[3142, 2793, 5443]",
  "recent_change_pp": "[-4.8, -2.1, -6.8]",
  "recent_pooled_change_pp": "-5.1",
  "last_6_vs_year_earlier_pp": "-0.2",
  "last_6_vs_year_earlier_z": "-0.71"
}
```

`e26` — operational; source `s4`; locator `{"csv_lines": [823, 824, 825, 826, 827, 828, 851, 852, 853, 854, 855, 856, 879, 880, 881, 882, 883, 884]}`

```json
[
  {
    "month": "2026-06",
    "service_requests": 56689.0,
    "closed_status_requests": 56689.0,
    "valid_resolution_time_requests": 56689.0,
    "avg_resolution_hours": 3.1839891336943675
  },
  {
    "month": "2026-07",
    "service_requests": 49082.0,
    "closed_status_requests": 48964.0,
    "valid_resolution_time_requests": 48964.0,
    "avg_resolution_hours": 2.892646965117229
  },
  {
    "month": "2026-08",
    "service_requests": 51216.0,
    "closed_status_requests": 51215.0,
    "valid_resolution_time_requests": 51216.0,
    "avg_resolution_hours": 3.3882277999062786
  }
]
```

`e27` — resolution_experience; source `s5`; locator `{"csv_lines": [735, 736, 737, 738, 739, 759, 760, 761, 762, 763, 785, 786, 787, 788, 789]}`

```json
[
  {
    "month": "2026-06",
    "survey_responses": 3142.0,
    "satisfied_responses": 395.0,
    "dissatisfied_responses": 2709.0,
    "avg_satisfaction_score": 1.5291791852323362,
    "satisfaction_rate_pct": 12.571610439210694
  },
  {
    "month": "2026-07",
    "survey_responses": 2793.0,
    "satisfied_responses": 427.0,
    "dissatisfied_responses": 2317.0,
    "avg_satisfaction_score": 1.6375073397780164,
    "satisfaction_rate_pct": 15.288220551378446
  },
  {
    "month": "2026-08",
    "survey_responses": 5443.0,
    "satisfied_responses": 576.0,
    "dissatisfied_responses": 4819.0,
    "avg_satisfaction_score": 1.4382087084328494,
    "satisfaction_rate_pct": 10.582399412088922
  }
]
```

`e28` — open_workload; source `s6`; locator `{"csv_lines": [813, 814, 815, 847, 848, 849, 881, 882, 883, 915, 916, 917, 949, 950, 951, 983, 984, 985]}`

```json
[
  {
    "month": "2026-06",
    "open_backlog_month_end": 228.0
  },
  {
    "month": "2026-07",
    "open_backlog_month_end": 318.0
  },
  {
    "month": "2026-08",
    "open_backlog_month_end": 457.0
  }
]
```

**Qwen interpretation — unverified; review required**

The resolution satisfaction for the complaint type 'ILLEGAL PARKING' has shown a sustained decline through 2026-08-01, as indicated by the ml_trend analysis (e25). This decline is supported by the resolution experience data (e27), which shows a drop in satisfaction rates from 12.6% in June to 10.6% in August. The operational data (e26) reveals a fluctuation in the average resolution hours, with a slight decrease in July but an increase in August. The open workload (e28) indicates a growing backlog, with the number of open cases increasing from 228 in June to 457 in August. These trends suggest a potential deterioration in customer experience, though the exact cause remains unclear. The data periods for the evidence differ, which may affect the interpretation of the trends and the co-occurrence of these indicators does not establish causality.

- The exact cause of the sustained decline in resolution satisfaction is not identified.
- The differences in observation periods across the evidence may affect the interpretation of the trends.
- The co-occurrence of the indicators does not establish a causal relationship.
**Limitations**

- Supporting tables retain their own periods; co-occurrence does not establish causality.

## 8. borough_analysis=MANHATTAN

resolution_satisfaction: sustained_decline through 2026-08-01

**Signals**

- resolution_satisfaction: **sustained_decline**, period `2026-08-01`.

**Risk indicators**

customer_experience_deterioration

**Evidence**

`e29` — ml_trend; source `s2`; locator `{"csv_line": 92}`

```json
{
  "latest_month": "2026-08-01",
  "recent_z_scores": "[-2.99, -1.6, -6.8]",
  "baseline_satisfied_pct": "37.9",
  "baseline_responses": "7361.0",
  "recent_satisfied_pct": "[30.5, 33.5, 23.9]",
  "recent_responses": "[387, 319, 560]",
  "recent_change_pp": "[-7.4, -4.3, -13.9]",
  "recent_pooled_change_pp": "-9.5",
  "last_6_vs_year_earlier_pp": "-7.4",
  "last_6_vs_year_earlier_z": "-5.94"
}
```

`e30` — operational; source `s4`; locator `{"csv_lines": [803, 809, 815, 820, 825, 831, 837, 843, 848, 853, 859, 865, 871, 876, 881]}`

```json
[
  {
    "month": "2026-06",
    "service_requests": 10165.0,
    "closed_status_requests": 9991.0,
    "valid_resolution_time_requests": 9991.0,
    "avg_resolution_hours": 32.34988689820839
  },
  {
    "month": "2026-07",
    "service_requests": 9113.0,
    "closed_status_requests": 8884.0,
    "valid_resolution_time_requests": 8885.0,
    "avg_resolution_hours": 23.469640742824982
  },
  {
    "month": "2026-08",
    "service_requests": 9250.0,
    "closed_status_requests": 9027.0,
    "valid_resolution_time_requests": 9027.0,
    "avg_resolution_hours": 20.281203722166836
  }
]
```

`e31` — resolution_experience; source `s5`; locator `{"csv_lines": [717, 722, 727, 732, 737, 742, 747, 752, 757, 761, 766, 771, 777, 782, 787]}`

```json
[
  {
    "month": "2026-06",
    "survey_responses": 387.0,
    "satisfied_responses": 118.0,
    "dissatisfied_responses": 254.0,
    "avg_satisfaction_score": 2.271635658914729,
    "satisfaction_rate_pct": 30.49095607235142
  },
  {
    "month": "2026-07",
    "survey_responses": 319.0,
    "satisfied_responses": 107.0,
    "dissatisfied_responses": 205.0,
    "avg_satisfaction_score": 2.354206896551724,
    "satisfaction_rate_pct": 33.542319749216304
  },
  {
    "month": "2026-08",
    "survey_responses": 560.0,
    "satisfied_responses": 134.0,
    "dissatisfied_responses": 416.0,
    "avg_satisfaction_score": 2.001605357142857,
    "satisfaction_rate_pct": 23.928571428571427
  }
]
```

`e32` — open_workload; source `s6`; locator `{"csv_lines": [99, 100, 101, 303, 304, 305, 507, 508, 509, 677, 678, 679, 881, 882, 883]}`

```json
[
  {
    "month": "2026-06",
    "open_backlog_month_end": 5266.0
  },
  {
    "month": "2026-07",
    "open_backlog_month_end": 5222.0
  },
  {
    "month": "2026-08",
    "open_backlog_month_end": 5468.0
  }
]
```

**Qwen interpretation — unverified; review required**

The resolution satisfaction metric shows a sustained decline in Manhattan through 2026-08-01, with recent satisfaction rates dropping to 23.9% in August 2026. This decline is supported by multiple data sources, including operational metrics, resolution experience surveys, and open workload data. However, the exact cause of the decline remains unclear, and the data periods for supporting evidence vary, which may affect the interpretation. The operational data indicates a reduction in average resolution hours, but this does not necessarily correlate with improved satisfaction. The open workload data shows an increase in backlog, which could contribute to the decline in satisfaction. The differences in observation periods across the evidence may introduce uncertainty in the interpretation of the trend.

- The exact cause of the sustained decline in resolution satisfaction is not established due to the lack of causal evidence.
- The observation periods for the supporting evidence vary, which may affect the interpretation of the trend.
**Limitations**

- Supporting tables retain their own periods; co-occurrence does not establish causality.

## 9. complaint_type=DAMAGED TREE | borough_analysis=QUEENS

request_volume: one_month_spike through 2026-09-01

**Signals**

- request_volume: **one_month_spike**, period `2026-09-01`.

**Risk indicators**

demand_pressure

**Evidence**

`e41` — ml_anomaly; source `s3`; locator `{"csv_line": 17}`

```json
{
  "latest_month": "2026-09-01",
  "recent_values": "[1813.0, 1656.0, 2425.0]",
  "recent_counts": "[1813, 1656, 2425]",
  "baseline_yoy_growth_pct": "4.5",
  "recent_yoy_growth_pct": "[17.5, 31.8, 127.1]",
  "recent_deviation_pct": "[12.4, 26.2, 117.3]",
  "recent_z_scores": "[0.43, 0.91, 4.08]",
  "excess_vs_expected_last_3_months": "1853.0"
}
```

`e42` — operational; source `s4`; locator `{"csv_lines": [838, 866, 894]}`

```json
[
  {
    "month": "2026-07",
    "service_requests": 1813.0,
    "closed_status_requests": 1250.0,
    "valid_resolution_time_requests": 1250.0,
    "avg_resolution_hours": 320.185
  },
  {
    "month": "2026-08",
    "service_requests": 1656.0,
    "closed_status_requests": 993.0,
    "valid_resolution_time_requests": 993.0,
    "avg_resolution_hours": 206.257
  },
  {
    "month": "2026-09",
    "service_requests": 2425.0,
    "closed_status_requests": 1045.0,
    "valid_resolution_time_requests": 1045.0,
    "avg_resolution_hours": 50.626
  }
]
```

`e43` — resolution_experience; source `s5`; locator `{"csv_lines": [748, 772, 798]}`

```json
[
  {
    "month": "2026-07",
    "survey_responses": 49.0,
    "satisfied_responses": 20.0,
    "dissatisfied_responses": 26.0,
    "avg_satisfaction_score": 2.694,
    "satisfaction_rate_pct": 40.816326530612244
  },
  {
    "month": "2026-08",
    "survey_responses": 77.0,
    "satisfied_responses": 38.0,
    "dissatisfied_responses": 35.0,
    "avg_satisfaction_score": 3.078,
    "satisfaction_rate_pct": 49.35064935064935
  },
  {
    "month": "2026-09",
    "survey_responses": 43.0,
    "satisfied_responses": 12.0,
    "dissatisfied_responses": 28.0,
    "avg_satisfaction_score": 2.279,
    "satisfaction_rate_pct": 27.906976744186046
  }
]
```

`e44` — open_workload; source `s6`; locator `{"csv_lines": [338, 339, 340]}`

```json
[
  {
    "month": "2026-07",
    "open_backlog_month_end": 6991.0
  },
  {
    "month": "2026-08",
    "open_backlog_month_end": 7407.0
  },
  {
    "month": "2026-09",
    "open_backlog_month_end": 8250.0
  }
]
```

**Qwen interpretation — unverified; review required**

The case involves a significant spike in service request volume for damaged trees in Queens, observed over the period ending 2026-09-01. The anomaly detection model identified a one-month spike in request volume, with the most recent month (2026-09) showing a sharp increase compared to the previous months (2026-08 and 2026-07). The recent values for request volume are 1813.0, 1656.0, and 2425.0, with a notable deviation from the baseline, as indicated by the recent deviation percentages and z-scores. The operational data shows that while the number of service requests increased, the number of closed status requests and valid resolution time requests decreased in the most recent month, suggesting potential delays or inefficiencies in resolution. The resolution experience data indicates a decline in customer satisfaction, with a satisfaction rate dropping to 27.9% in 2026-09, compared to higher rates in the previous months. The open workload data shows a continuous increase in the backlog, with the backlog reaching 8250.0 by the end of 2026-09. These observations highlight a growing demand pressure and potential operational challenges, but the data does not establish causality between the spike in requests and the operational or customer experience outcomes. The differences in observation periods may affect the interpretation of trends and the reliability of the data, as the periods for supporting tables are not aligned with the main analysis period.

- The data does not establish causality between the spike in request volume and the operational or customer experience outcomes.
- The differences in observation periods may affect the interpretation of trends and the reliability of the data.
- The recent deviation percentages and z-scores suggest a significant increase in request volume, but the exact impact on operational performance is unclear.
**Limitations**

- Supporting tables retain their own periods; co-occurrence does not establish causality.

## 10. complaint_type=MISSED COLLECTION | borough_analysis=STATEN ISLAND

request_volume: one_month_spike through 2026-09-01

**Signals**

- request_volume: **one_month_spike**, period `2026-09-01`.

**Risk indicators**

demand_pressure

**Evidence**

`e45` — ml_anomaly; source `s3`; locator `{"csv_line": 36}`

```json
{
  "latest_month": "2026-09-01",
  "recent_values": "[531.0, 552.0, 507.0]",
  "recent_counts": "[531, 552, 507]",
  "baseline_yoy_growth_pct": "-24.7",
  "recent_yoy_growth_pct": "[-18.8, -22.5, 13.4]",
  "recent_deviation_pct": "[7.8, 2.9, 50.6]",
  "recent_z_scores": "[1.02, 0.38, 6.6]",
  "excess_vs_expected_last_3_months": "224.0"
}
```

`e46` — operational; source `s4`; locator `{"csv_lines": [845, 873, 901]}`

```json
[
  {
    "month": "2026-07",
    "service_requests": 531.0,
    "closed_status_requests": 531.0,
    "valid_resolution_time_requests": 531.0,
    "avg_resolution_hours": 77.676
  },
  {
    "month": "2026-08",
    "service_requests": 552.0,
    "closed_status_requests": 552.0,
    "valid_resolution_time_requests": 552.0,
    "avg_resolution_hours": 56.857
  },
  {
    "month": "2026-09",
    "service_requests": 507.0,
    "closed_status_requests": 473.0,
    "valid_resolution_time_requests": 473.0,
    "avg_resolution_hours": 57.70400000000001
  }
]
```

`e47` — resolution_experience; source `s5`; locator `{"csv_lines": [754, 779, 804]}`

```json
[
  {
    "month": "2026-07",
    "survey_responses": 55.0,
    "satisfied_responses": 36.0,
    "dissatisfied_responses": 18.0,
    "avg_satisfaction_score": 3.564,
    "satisfaction_rate_pct": 65.45454545454545
  },
  {
    "month": "2026-08",
    "survey_responses": 92.0,
    "satisfied_responses": 62.0,
    "dissatisfied_responses": 30.0,
    "avg_satisfaction_score": 3.62,
    "satisfaction_rate_pct": 67.3913043478261
  },
  {
    "month": "2026-09",
    "survey_responses": 57.0,
    "satisfied_responses": 39.0,
    "dissatisfied_responses": 16.0,
    "avg_satisfaction_score": 3.579,
    "satisfaction_rate_pct": 68.42105263157895
  }
]
```

`e48` — open_workload; source `s6`; locator `{"csv_lines": [576, 577, 578]}`

```json
[
  {
    "month": "2026-07",
    "open_backlog_month_end": 77.0
  },
  {
    "month": "2026-08",
    "open_backlog_month_end": 43.0
  },
  {
    "month": "2026-09",
    "open_backlog_month_end": 34.0
  }
]
```

**Qwen interpretation — unverified; review required**

The case involves a one-month spike in service request volume for the 'MISSED COLLECTION' complaint type in Staten Island, observed through 2026-09-01. The anomaly detection model identified this spike as significant, with a z-score of 6.6 for the most recent month. The volume of service requests increased from 531.0 in July to 552.0 in August, then dropped to 507.0 in September. However, the number of closed status requests decreased from 531.0 to 473.0 in September, indicating a potential operational delay or backlog. Satisfaction rates for resolution experience improved slightly from 65.45% in July to 68.42% in September, but the exact relationship between service request volume and customer satisfaction remains unclear. The open backlog decreased from 77.0 in July to 34.0 in September, suggesting some resolution of pending work. However, the data does not establish a causal link between the spike in request volume and the observed outcomes, and the periods of observation differ across data sources, which may affect the interpretation of trends.

- The data does not establish a causal relationship between the spike in request volume and the observed outcomes.
- The periods of observation differ across data sources, which may affect the interpretation of trends.
- The exact relationship between service request volume and customer satisfaction remains unclear.
**Limitations**

- Supporting tables retain their own periods; co-occurrence does not establish causality.

## 11. agency=DOT

request_volume: forecast_demand_pressure through 2026-10-01

**Signals**

- request_volume: **forecast_demand_pressure**, period `2026-10-01`.

**Risk indicators**

demand_pressure

**Evidence**

`e51` — derived_forecast_comparison; source `s7`; locator `{"json_pointer": "/configuration"}`

```json
[
  {
    "period": "2026-10-01",
    "previous_year_actual": 4829.0,
    "predicted_change_pct": 55.51460966253041
  },
  {
    "period": "2026-11-01",
    "previous_year_actual": 4049.0,
    "predicted_change_pct": 55.51460966253041
  },
  {
    "period": "2026-12-01",
    "previous_year_actual": 4830.0,
    "predicted_change_pct": 55.51460966253041
  }
]
```

`e52` — operational; source `s4`; locator `{"csv_lines": [829, 830, 831, 832, 833, 834, 857, 858, 859, 860, 861, 862, 885, 886, 887, 888, 889, 890]}`

```json
[
  {
    "month": "2026-07",
    "service_requests": 10145.0,
    "closed_status_requests": 9335.0,
    "valid_resolution_time_requests": 9337.0,
    "avg_resolution_hours": 90.85135107636285
  },
  {
    "month": "2026-08",
    "service_requests": 9552.0,
    "closed_status_requests": 8737.0,
    "valid_resolution_time_requests": 8736.0,
    "avg_resolution_hours": 90.46984237637363
  },
  {
    "month": "2026-09",
    "service_requests": 8001.0,
    "closed_status_requests": 6814.0,
    "valid_resolution_time_requests": 6811.0,
    "avg_resolution_hours": 57.348131845543975
  }
]
```

`e53` — resolution_experience; source `s5`; locator `{"csv_lines": [740, 741, 742, 743, 744, 764, 765, 766, 767, 768, 790, 791, 792, 793, 794]}`

```json
[
  {
    "month": "2026-07",
    "survey_responses": 243.0,
    "satisfied_responses": 87.0,
    "dissatisfied_responses": 131.0,
    "avg_satisfaction_score": 2.613230452674897,
    "satisfaction_rate_pct": 35.80246913580247
  },
  {
    "month": "2026-08",
    "survey_responses": 265.0,
    "satisfied_responses": 88.0,
    "dissatisfied_responses": 161.0,
    "avg_satisfaction_score": 2.4601094339622644,
    "satisfaction_rate_pct": 33.20754716981132
  },
  {
    "month": "2026-09",
    "survey_responses": 150.0,
    "satisfied_responses": 49.0,
    "dissatisfied_responses": 87.0,
    "avg_satisfaction_score": 2.47352,
    "satisfaction_rate_pct": 32.666666666666664
  }
]
```

`e54` — open_workload; source `s6`; locator `{"csv_lines": [32, 33, 34, 66, 67, 68, 100, 101, 102, 134, 135, 136, 168, 169, 170, 202, 203, 204]}`

```json
[
  {
    "month": "2026-07",
    "open_backlog_month_end": 13473.0
  },
  {
    "month": "2026-08",
    "open_backlog_month_end": 14792.0
  },
  {
    "month": "2026-09",
    "open_backlog_month_end": 14607.0
  }
]
```

**Qwen interpretation — unverified; review required**

The provided evidence indicates a forecasted demand pressure for the request_volume metric through 2026-10-01, with a predicted change of 55.51% year-on-year. However, the forecast pressure threshold (20.0% year-on-year) is noted as a screening policy, not a production alert, which suggests that the threshold is not a direct trigger for action. The evidence also highlights that forecast uncertainty and model validation quality require review in Phase 5. The operational data from 2026-07 to 2026-09 shows a fluctuation in service requests and resolution times, with a notable drop in satisfaction rates. The open workload data indicates an increasing backlog, which may contribute to operational delays. However, the evidence does not establish causality between these factors, and the risk level remains unassigned due to the need for Phase 5 review.

- The forecast pressure threshold (20.0% year-on-year) is a screening policy, not a production alert, which may not directly indicate a need for action.
- Forecast uncertainty and model validation quality require review in Phase 5, which means the current data may not be fully reliable.
- The evidence does not establish causality between the observed changes in demand pressure, operational performance, and customer satisfaction.
**Limitations**

- Forecast pressure threshold (20.0% year-on-year) is screening policy, not a production alert.
- Forecast uncertainty and model validation quality must be reviewed by Phase 5.
- Supporting tables retain their own periods; co-occurrence does not establish causality.

## Source traceability

- `s1`: `/Users/bytedance/Documents/ChatGPT/Notes/CitySignal/CitySignalAA/ml/ml_outputs/trends_anomalies/2026-10-23_202059_trends-anomalies_trend-anomaly_995d16/findings.json`; SHA-256 `78488fb6ea5766ab37545d2fc797a05388e3ea6c5cd6a5a4ed26273654a7095f`.
- `s2`: `/Users/bytedance/Documents/ChatGPT/Notes/CitySignal/CitySignalAA/ml/ml_outputs/trends_anomalies/2026-10-23_202059_trends-anomalies_trend-anomaly_995d16/trend_scan.csv`; SHA-256 `3b2647b9d7913f5c3314957fc13a7f11bc3c80296696e11b118783e99636a17f`.
- `s3`: `/Users/bytedance/Documents/ChatGPT/Notes/CitySignal/CitySignalAA/ml/ml_outputs/trends_anomalies/2026-10-23_202059_trends-anomalies_trend-anomaly_995d16/anomaly_scan.csv`; SHA-256 `b6a28aef913ec762916f9ee5022d7b6148fb22edb2639bf84d32386d8e93e1c1`.
- `s4`: `/Users/bytedance/Documents/ChatGPT/Notes/CitySignal/CitySignal_Data/processed/service_requests/service_requests_monthly_aggregate.csv`; SHA-256 `77d7572091024df53102e7ca283075209186b73c0fea52fea5f88b48fa6b2577`.
- `s5`: `/Users/bytedance/Documents/ChatGPT/Notes/CitySignal/CitySignal_Data/processed/resolution_satisfaction/resolution_satisfaction_monthly_aggregate.csv`; SHA-256 `20b68d8c8e3ee462b7325dd10db9a06cd5322c7ab56da40831ffd9f3ee0edfa4`.
- `s6`: `/Users/bytedance/Documents/ChatGPT/Notes/CitySignal/CitySignal_Data/processed/service_requests/service_requests_backlog_monthly.csv`; SHA-256 `48006034d69649910bf1722d315b472df1b29d58e42c28211c6f688f9536886e`.
- `s7`: `/Users/bytedance/Documents/ChatGPT/Notes/CitySignal/CitySignalAA/ml/ml_outputs/artifacts/runs/2026-10-23_214051_forecast-only_service_requests_DOT_b2cf21/results.json`; SHA-256 `837a1adea9cf175e5a1e31c23f26ecb32c84ea1823eeac246051ce04c66088cf`.
- `s8`: `/Users/bytedance/Documents/ChatGPT/Notes/CitySignal/CitySignalAA/ml/ml_outputs/artifacts/runs/ad2302b51f85424196cc59cf7903f2d7/results.json`; SHA-256 `ca6288690ef0fd3448b121cd7751832640b1e4378ebfa178771d2acad7203d17`.
- `s9`: `/Users/bytedance/Documents/ChatGPT/Notes/CitySignal/CitySignalAA/ml/ml_outputs/artifacts/runs/2026-10-23_214051_forecast-only_service_requests_DOT_b2cf21/forecasts.csv`; SHA-256 `5d7948bf75ffad7bcc90327320030621bca2d2dc81587db07535de4c4ce4cd64`.
- `s10`: `/Users/bytedance/Documents/ChatGPT/Notes/CitySignal/CitySignalAA/ml/ml_outputs/artifacts/runs/2026-10-23_214051_forecast-only_service_requests_DOT_b2cf21/historical_actuals.csv`; SHA-256 `89adb28b3bbdd532813f005f59983d3a085be34e2cc99372c458d1ff1be46757`.
- `s11`: `/Users/bytedance/Documents/ChatGPT/Notes/CitySignal/CitySignalAA/ml/ml_outputs/artifacts/runs/ad2302b51f85424196cc59cf7903f2d7/forecasts.csv`; SHA-256 `3edb0f6e13ca9c1ee3239ca568c5d43f0587d85ff416df250acc75d689ec458d`.
- `s12`: `/Users/bytedance/Documents/ChatGPT/Notes/CitySignal/CitySignalAA/ml/ml_outputs/artifacts/runs/ad2302b51f85424196cc59cf7903f2d7/historical_actuals.csv`; SHA-256 `3c4e995b008ec16074ea8afd0b25ce397f17a779baf86beecddcf09e5df7477a`.
- `s13`: `/Users/bytedance/Documents/ChatGPT/Notes/CitySignal/CitySignalAA/ml/ml_outputs/artifacts/runs/2026-10-23_194357_multilevel_service_requests_d2fa5c/results.json`; SHA-256 `fe3aa5f8b0c1188b9741eb40b75f89469f2041866ec73a21eabef7313d5f30b6`.
- `s14`: `/Users/bytedance/Documents/ChatGPT/Notes/CitySignal/CitySignalAA/ml/ml_outputs/artifacts/runs/2026-10-23_194357_multilevel_service_requests_d2fa5c/multilevel_forecasts.csv`; SHA-256 `af42bcbe7967ac9eccd326acc4a2a1368882c51892421a59129eaf181ccce2d5`.

## Guardrails

- Detections are screening signals, not validated production alerts or causal conclusions.
- Request increases indicate demand pressure, not proven service failure; decreases alone are not deterioration.
- Survey results represent respondents only; fewer than 30 responses are insufficient.
- Citywide call-center satisfaction must never be attributed to an agency, service or borough.
- Closure rate alone is not service quality. Outcome months have different maturity cutoffs.
- Budget and facilities are context only, not causal explanations; budget is not actual spending.
- Phase 5 must decide priority and action; Phase 4 never executes actions.
