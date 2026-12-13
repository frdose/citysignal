from pathlib import Path

import pandas as pd


SERVICE_FILE = Path(
    r"D:\CitySignal_Data\processed\service_requests"
    r"\service_requests_monthly_aggregate.csv"
)

RESOLUTION_FILE = Path(
    r"D:\CitySignal_Data\processed\resolution_satisfaction"
    r"\resolution_satisfaction_monthly_aggregate.csv"
)


def main():

    print()
    print("=" * 70)
    print("CITYSIGNAL CROSS-DATASET JOIN KEY INSPECTION")
    print("=" * 70)

    service = pd.read_csv(
        SERVICE_FILE,
        low_memory=False,
    )

    resolution = pd.read_csv(
        RESOLUTION_FILE,
        low_memory=False,
    )

    print()
    print("--- SERVICE REQUESTS AGENCIES ---")
    print(
        sorted(
            service["agency"]
            .dropna()
            .unique()
            .tolist()
        )
    )

    print()
    print("--- RESOLUTION AGENCIES ---")
    print(
        sorted(
            resolution["agency"]
            .dropna()
            .unique()
            .tolist()
        )
    )

    print()
    print("--- SERVICE REQUESTS COMPLAINT TYPES ---")
    print(
        sorted(
            service["complaint_type"]
            .dropna()
            .unique()
            .tolist()
        )
    )

    print()
    print("--- RESOLUTION COMPLAINT TYPES ---")
    print(
        sorted(
            resolution["complaint_type"]
            .dropna()
            .unique()
            .tolist()
        )
    )

    print()
    print("--- SERVICE REQUESTS BOROUGHS ---")
    print(
        sorted(
            service["borough_analysis"]
            .dropna()
            .unique()
            .tolist()
        )
    )

    print()
    print("--- RESOLUTION BOROUGHS ---")
    print(
        sorted(
            resolution["borough_analysis"]
            .dropna()
            .unique()
            .tolist()
        )
    )

    print()
    print("--- YEAR_MONTH DATA TYPES ---")

    print(
        "Service:",
        service["year_month"].dtype,
    )

    print(
        "Resolution:",
        resolution["year_month"].dtype,
    )

    print()
    print("=" * 70)
    print("JOIN KEY INSPECTION COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    main()