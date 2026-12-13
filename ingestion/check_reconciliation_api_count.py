from ingestion.incremental_window import (
    get_incremental_window,
)

from ingestion.service_requests_fetcher import (
    get_service_requests_client,
    build_core_services_condition,
    format_socrata_datetime,
    DATASET_ID,
)


def count_reconciliation_api_records():

    window = get_incremental_window()

    start_date = format_socrata_datetime(
        window["reconciliation_start"]
    )

    end_date = format_socrata_datetime(
        window["incremental_end"]
    )

    service_condition = (
        build_core_services_condition()
    )

    where_clause = (
        f"created_date >= '{start_date}' "
        f"AND created_date < '{end_date}' "
        f"AND {service_condition}"
    )

    client = get_service_requests_client()

    try:

        results = client.get(
            DATASET_ID,
            select="count(*) as total",
            where=where_clause,
        )

    finally:

        client.close()

    total = int(
        results[0]["total"]
    )

    return window, total


if __name__ == "__main__":

    window, total = (
        count_reconciliation_api_records()
    )

    print()
    print(
        "CITYSIGNAL RECONCILIATION API COUNT"
    )
    print("=" * 60)

    print(
        "Start:",
        window["reconciliation_start"],
    )

    print(
        "End:",
        window["incremental_end"],
    )

    print(
        "Current API records:",
        total,
    )