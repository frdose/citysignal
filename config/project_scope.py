# ============================================================
# CitySignal - Central Project Scope
# ============================================================

PROJECT_NAME = "CitySignal"

# ------------------------------------------------------------
# Main analysis period
# ------------------------------------------------------------

START_DATE = "2024-01-01T00:00:00"
END_DATE = "2027-01-01T00:00:00"

CORE_YEARS = [
    2024,
    2025,
    2026
]

# ------------------------------------------------------------
# Core service scope
# ------------------------------------------------------------

CORE_SERVICES = [
    ("NYPD", "ILLEGAL PARKING"),
    ("HPD", "HEAT/HOT WATER"),
    ("DSNY", "MISSED COLLECTION"),
    ("DOT", "STREET CONDITION"),
    ("DPR", "DAMAGED TREE"),
]

# ------------------------------------------------------------
# Geographic scope
# ------------------------------------------------------------

CORE_BOROUGHS = [
    "BRONX",
    "BROOKLYN",
    "MANHATTAN",
    "QUEENS",
    "STATEN ISLAND",
]

# ------------------------------------------------------------
# Core datasets
# ------------------------------------------------------------

SERVICE_REQUESTS_DATASET_ID = "erm2-nwe9"
RESOLUTION_SATISFACTION_DATASET_ID = "5ijn-vbdv"

# ------------------------------------------------------------
# Supporting datasets
# ------------------------------------------------------------

CUSTOMER_SATISFACTION_DATASET_ID = "kizp-4dfk"

# Facilities and Budget dataset IDs will be added
# when their contextual modules are integrated.