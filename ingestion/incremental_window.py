from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from config.project_scope import START_DATE
from ingestion.incremental_state import load_ingestion_state


NYC_TIMEZONE = ZoneInfo("America/New_York")

# Re-read one previous day when using a checkpoint.
# This overlap protects records around the checkpoint boundary.
CHECKPOINT_OVERLAP_DAYS = 1

# Recent records will later be rechecked for status updates.
RECONCILIATION_DAYS = 90


def _to_date(value):
    """
    Convert a project date/checkpoint value to a date object.
    """

    if value is None:
        return None

    return datetime.fromisoformat(
        str(value)[:10]
    ).date()


def get_incremental_window():
    """
    Plan the next NYC311 incremental ingestion window.

    No API call is made here.

    If no checkpoint exists yet, the function reports that
    bootstrap initialization is required rather than
    automatically downloading the full historical dataset.
    """

    state = load_ingestion_state()

    today_nyc = datetime.now(
        NYC_TIMEZONE
    ).date()

    # Exclusive upper boundary.
    end_date = today_nyc + timedelta(
        days=1
    )

    project_start = _to_date(
        START_DATE
    )

    checkpoint_date = _to_date(
        state.get(
            "last_created_date"
        )
    )

    # --------------------------------------------------------
    # No checkpoint yet
    # --------------------------------------------------------

    if checkpoint_date is None:

        reconciliation_start = max(
            project_start,
            today_nyc
            - timedelta(
                days=RECONCILIATION_DAYS
            )
        )

        return {
            "bootstrap_required": True,
            "incremental_start": None,
            "incremental_end": str(
                end_date
            ),
            "reconciliation_start": str(
                reconciliation_start
            ),
        }

    # --------------------------------------------------------
    # Existing checkpoint
    # --------------------------------------------------------

    incremental_start = max(
        project_start,
        checkpoint_date
        - timedelta(
            days=CHECKPOINT_OVERLAP_DAYS
        )
    )

    reconciliation_start = max(
        project_start,
        today_nyc
        - timedelta(
            days=RECONCILIATION_DAYS
        )
    )

    return {
        "bootstrap_required": False,
        "incremental_start": str(
            incremental_start
        ),
        "incremental_end": str(
            end_date
        ),
        "reconciliation_start": str(
            reconciliation_start
        ),
    }


if __name__ == "__main__":

    window = get_incremental_window()

    print()
    print("CITYSIGNAL INCREMENTAL WINDOW")
    print("=" * 50)

    for key, value in window.items():
        print(f"{key}: {value}")