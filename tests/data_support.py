"""Tests that read the CitySignal_Data files are skipped, with the reason, when that folder is not found.

The folder is located like the application does: CIVICPULSE_DATA_DIR, else ../CitySignal_Data next to
CitySignalAA. Skipping is reported in the summary ("skipped=..."), so missing data is never mistaken for a pass.
"""
import unittest

from intelligence import citydata as cd

REQUIRED = ('processed/service_requests/service_requests_backlog_monthly.csv',
            'processed/service_requests/service_requests_monthly_aggregate.csv',
            'processed/resolution_satisfaction/resolution_satisfaction_monthly_aggregate.csv')
MISSING = [f for f in REQUIRED if not (cd.data_root() / f).exists()]
DATA_AVAILABLE = not MISSING
REASON = (f'CitySignal_Data not found at {cd.data_root()} (missing {", ".join(MISSING)}). Put the CitySignal_Data '
          f'folder next to CitySignalAA or set CIVICPULSE_DATA_DIR to it.') if MISSING else ''

needs_city_data = unittest.skipUnless(DATA_AVAILABLE, REASON)
