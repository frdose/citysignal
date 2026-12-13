import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

configured_data_root = os.environ.get(
    "CIVICPULSE_DATA_DIR"
)

DATA_ROOT = (
    Path(configured_data_root)
    if configured_data_root
    else PROJECT_ROOT.parent / "CitySignal_Data"
)
