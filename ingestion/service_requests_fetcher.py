import os
import time

import pandas as pd
import requests
from sodapy import Socrata
from dotenv import load_dotenv

from config.project_scope import (
    SERVICE_REQUESTS_DATASET_ID,
    CORE_SERVICES,
)


load_dotenv()


# ============================================================
# NYC OPEN DATA CONFIGURATION
# ============================================================

DOMAIN = "data.cityofnewyork.us"

DATASET_ID = SERVICE_REQUESTS_DATASET_ID

APP_TOKEN = os.getenv("NYC_APP_TOKEN")

PAGE_SIZE = 50000
MAX_FETCH_ATTEMPTS = 4
RETRYABLE_STATUS_CODES = {
    429,
    500,
    502,
    503,
    504,
}


SERVICE_REQUEST_FIELDS = [
    "unique_key",
    "created_date",
    "closed_date",
    "agency",
    "agency_name",
    "complaint_type",
    "descriptor",
    "location_type",
    "incident_zip",
    "status",
    "due_date",
    "resolution_description",
    "resolution_action_updated_date",
    "borough",
    "open_data_channel_type",
    "latitude",
    "longitude",
]


# ============================================================
# CLIENT
# ============================================================

def get_service_requests_client():
    """
    Create a reusable Socrata client for
    NYC 311 Service Requests.
    """

    return Socrata(
        DOMAIN,
        APP_TOKEN,
        timeout=60,
    )


# ============================================================
# DATE FORMATTER
# ============================================================

def format_socrata_datetime(value):
    """
    Convert a date value into a Socrata-compatible
    datetime string.

    Accepts either:
    2026-10-01
    or
    2026-10-01T02:02:16
    """

    text = str(value)

    if "T" in text:
        return text

    return f"{text}T00:00:00.000"


# ============================================================
# CORE SERVICE CONDITION
# ============================================================

def build_core_services_condition():
    """
    Build the SoQL condition for the five
    CitySignal core services.

    The scope comes directly from
    config/project_scope.py.
    """

    service_conditions = []

    for agency, complaint_type in CORE_SERVICES:

        agency_safe = agency.replace(
            "'",
            "''",
        )

        complaint_safe = complaint_type.replace(
            "'",
            "''",
        )

        condition = (
    f"(upper(agency) = '{agency_safe.upper()}' "
    f"AND upper(complaint_type) = '{complaint_safe.upper()}')"
)

        service_conditions.append(
            condition
        )

    return (
        "("
        + " OR ".join(service_conditions)
        + ")"
    )


# ============================================================
# FETCH ONE PAGE
# ============================================================

def fetch_service_requests_page(
    start_date=None,
    end_date=None,
    limit=PAGE_SIZE,
    offset=0,
    core_services_only=False,
):
    """
    Fetch one ordered page from NYC 311 Service Requests.

    start_date:
        Inclusive created_date boundary.

    end_date:
        Exclusive created_date boundary.

    core_services_only:
        False -> broader NYC311 monitoring fetch.
        True  -> CitySignal five-service analytical scope.

    This function only fetches data.
    It does not clean, delete, or overwrite records.
    """

    client = get_service_requests_client()

    query = {
        "select": ",".join(
            SERVICE_REQUEST_FIELDS
        ),
        "order": "created_date, unique_key",
        "limit": limit,
        "offset": offset,
    }

    conditions = []

    # --------------------------------------------------------
    # DATE FILTER
    # --------------------------------------------------------

    if start_date is not None:

        start_datetime = (
            format_socrata_datetime(
                start_date
            )
        )

        conditions.append(
            f"created_date >= "
            f"'{start_datetime}'"
        )

    if end_date is not None:

        end_datetime = (
            format_socrata_datetime(
                end_date
            )
        )

        conditions.append(
            f"created_date < "
            f"'{end_datetime}'"
        )

    # --------------------------------------------------------
    # CORE ANALYTICAL SCOPE
    # --------------------------------------------------------

    if core_services_only:

        conditions.append(
            build_core_services_condition()
        )

    if conditions:

        query["where"] = (
            " AND ".join(
                conditions
            )
        )

    try:
        for attempt in range(1, MAX_FETCH_ATTEMPTS + 1):
            try:
                results = client.get(
                    DATASET_ID,
                    **query,
                )

                return pd.DataFrame.from_records(
                    results
                )

            except (
                requests.exceptions.ConnectionError,
                requests.exceptions.Timeout,
                requests.exceptions.HTTPError,
            ) as error:
                response = getattr(error, "response", None)
                status_code = getattr(response, "status_code", None)
                retryable = (
                    status_code in RETRYABLE_STATUS_CODES
                    or isinstance(
                        error,
                        (
                            requests.exceptions.ConnectionError,
                            requests.exceptions.Timeout,
                        ),
                    )
                )

                if not retryable or attempt == MAX_FETCH_ATTEMPTS:
                    raise

                retry_after = (
                    response.headers.get("Retry-After")
                    if response is not None
                    else None
                )
                try:
                    delay = float(retry_after)
                except (TypeError, ValueError):
                    delay = 2 ** (attempt - 1)

                print(
                    f"Temporary Socrata API error"
                    f"{f' (HTTP {status_code})' if status_code else ''}. "
                    f"Retrying in {delay:g} seconds "
                    f"(attempt {attempt + 1}/{MAX_FETCH_ATTEMPTS})..."
                )
                time.sleep(delay)

    finally:

        client.close()


# ============================================================
# LOCAL TEST
# ============================================================

if __name__ == "__main__":

    test_df = fetch_service_requests_page(
        start_date="2026-09-30",
        end_date="2026-10-01",
        limit=100,
        core_services_only=True,
    )

    print()
    print(
        "CITYSIGNAL CORE SERVICE FETCHER TEST"
    )
    print("=" * 50)

    print(
        "Rows:",
        len(test_df),
    )

    print(
        "Columns:",
        len(test_df.columns),
    )

    if (
        not test_df.empty
        and "agency" in test_df.columns
        and "complaint_type" in test_df.columns
    ):

        returned_pairs = set(
            tuple(row)
            for row in (
                test_df[
                    [
                        "agency",
                        "complaint_type",
                    ]
                ]
                .dropna()
                .drop_duplicates()
                .values
                .tolist()
            )
        )

        allowed_pairs = set(
            CORE_SERVICES
        )

        unexpected_pairs = (
            returned_pairs
            - allowed_pairs
        )

        print()
        print(
            "Returned service pairs:"
        )

        for pair in sorted(
            returned_pairs
        ):
            print(
                f" - {pair[0]} | {pair[1]}"
            )

        print()
        print(
            "Unexpected service pairs:",
            unexpected_pairs,
        )

    print()
    print(
        test_df.head()
    )