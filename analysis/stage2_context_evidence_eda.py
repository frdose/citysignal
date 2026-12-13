from pathlib import Path

import pandas as pd


FACILITIES_FILE = Path(
    r"D:\CitySignal_Data\processed\facilities"
    r"\facilities_core_agency_borough_context.csv"
)

BUDGET_FILE = Path(
    r"D:\CitySignal_Data\processed\budget"
    r"\budget_agency_fiscal_year_context.csv"
)

OUTPUT_FOLDER = Path(
    r"D:\CitySignal_Data\analysis\stage2"
)

OUTPUT_FOLDER.mkdir(
    parents=True,
    exist_ok=True,
)


FACILITY_AGENCY_FILE = (
    OUTPUT_FOLDER
    / "facilities_context_by_agency.csv"
)

FACILITY_BOROUGH_FILE = (
    OUTPUT_FOLDER
    / "facilities_context_by_agency_borough.csv"
)

BUDGET_AGENCY_YEAR_FILE = (
    OUTPUT_FOLDER
    / "budget_context_by_agency_fiscal_year.csv"
)

BUDGET_TREND_FILE = (
    OUTPUT_FOLDER
    / "budget_context_2024_2026_change.csv"
)


EXPECTED_FACILITY_AGENCIES = {
    "DOT",
    "DPR",
    "DSNY",
    "NYPD",
}

EXPECTED_BUDGET_AGENCIES = {
    "DOT",
    "DPR",
    "DSNY",
    "HPD",
    "NYPD",
}

EXPECTED_BOROUGHS = {
    "BRONX",
    "BROOKLYN",
    "MANHATTAN",
    "QUEENS",
    "STATEN ISLAND",
}

EXPECTED_FISCAL_YEARS = {
    2024,
    2025,
    2026,
}


def prepare_facilities(df):

    df = df.copy()

    df["citysignal_agency"] = (
        df["citysignal_agency"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    df["borough_analysis"] = (
        df["borough_analysis"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    return df


def prepare_budget(df):

    df = df.copy()

    df["citysignal_agency"] = (
        df["citysignal_agency"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    df["fiscal_year"] = pd.to_numeric(
        df["fiscal_year"],
        errors="coerce",
    ).astype("Int64")

    return df


def build_facility_agency_summary(facilities):

    agency = (
        facilities.groupby(
            "citysignal_agency"
        )
        .agg(
            facility_count=(
                "facility_count",
                "sum",
            ),
            valid_geo_facilities=(
                "valid_geo_facilities",
                "sum",
            ),
            usable_capacity_facilities=(
                "usable_capacity_facilities",
                "sum",
            ),
            facilities_with_name=(
                "facilities_with_name",
                "sum",
            ),
            facilities_with_address=(
                "facilities_with_address",
                "sum",
            ),
        )
        .reset_index()
    )

    total_facilities = (
        agency["facility_count"]
        .sum()
    )

    agency["facility_share_pct"] = (
        agency["facility_count"]
        / total_facilities
        * 100
    ).round(2)

    agency["valid_geo_rate_pct"] = (
        agency["valid_geo_facilities"]
        / agency["facility_count"]
        * 100
    ).round(2)

    agency["name_coverage_pct"] = (
        agency["facilities_with_name"]
        / agency["facility_count"]
        * 100
    ).round(2)

    agency["address_coverage_pct"] = (
        agency["facilities_with_address"]
        / agency["facility_count"]
        * 100
    ).round(2)

    agency = (
        agency.sort_values(
            "facility_count",
            ascending=False,
        )
        .reset_index(
            drop=True
        )
    )

    return agency


def build_facility_borough_summary(facilities):

    df = facilities.copy()

    agency_totals = (
        df.groupby(
            "citysignal_agency"
        )["facility_count"]
        .transform("sum")
    )

    df["agency_facility_share_pct"] = (
        df["facility_count"]
        / agency_totals
        * 100
    ).round(2)

    df = (
        df.sort_values(
            [
                "citysignal_agency",
                "facility_count",
            ],
            ascending=[
                True,
                False,
            ],
        )
        .reset_index(
            drop=True
        )
    )

    return df


def build_budget_agency_year_summary(budget):

    df = budget.copy()

    fiscal_year_totals = (
        df.groupby(
            "fiscal_year"
        )["current_modified_budget_amount"]
        .transform("sum")
    )

    df["share_of_core_agency_budget_pct"] = (
        df["current_modified_budget_amount"]
        / fiscal_year_totals
        * 100
    ).round(2)

    df = (
        df.sort_values(
            [
                "fiscal_year",
                "current_modified_budget_amount",
            ],
            ascending=[
                True,
                False,
            ],
        )
        .reset_index(
            drop=True
        )
    )

    return df


def build_budget_change_summary(budget):

    rows = []

    for agency in sorted(
        budget[
            "citysignal_agency"
        ].unique()
    ):

        agency_df = (
            budget[
                budget[
                    "citysignal_agency"
                ] == agency
            ]
            .sort_values(
                "fiscal_year"
            )
        )

        row_2024 = agency_df[
            agency_df["fiscal_year"] == 2024
        ].iloc[0]

        row_2026 = agency_df[
            agency_df["fiscal_year"] == 2026
        ].iloc[0]

        budget_2024 = float(
            row_2024[
                "current_modified_budget_amount"
            ]
        )

        budget_2026 = float(
            row_2026[
                "current_modified_budget_amount"
            ]
        )

        change_amount = (
            budget_2026
            - budget_2024
        )

        change_pct = (
            change_amount
            / budget_2024
            * 100
        )

        rows.append(
            {
                "citysignal_agency":
                    agency,

                "modified_budget_2024":
                    budget_2024,

                "modified_budget_2026":
                    budget_2026,

                "change_2024_to_2026":
                    change_amount,

                "change_2024_to_2026_pct":
                    round(
                        change_pct,
                        2,
                    ),

                "positions_2024":
                    int(
                        row_2024[
                            "current_modified_budget_positions"
                        ]
                    ),

                "positions_2026":
                    int(
                        row_2026[
                            "current_modified_budget_positions"
                        ]
                    ),
            }
        )

    result = pd.DataFrame(
        rows
    )

    result = (
        result.sort_values(
            "change_2024_to_2026_pct",
            ascending=False,
        )
        .reset_index(
            drop=True
        )
    )

    return result


def main():

    print()
    print("=" * 80)
    print(
        "CITYSIGNAL STAGE 2 - "
        "FACILITIES & BUDGET CONTEXT EDA"
    )
    print("=" * 80)

    facilities = pd.read_csv(
        FACILITIES_FILE,
        low_memory=False,
    )

    budget = pd.read_csv(
        BUDGET_FILE,
        low_memory=False,
    )

    facilities = prepare_facilities(
        facilities
    )

    budget = prepare_budget(
        budget
    )

    # --------------------------------------------------------
    # Validation
    # --------------------------------------------------------

    actual_facility_agencies = set(
        facilities[
            "citysignal_agency"
        ].unique()
    )

    actual_budget_agencies = set(
        budget[
            "citysignal_agency"
        ].unique()
    )

    actual_boroughs = set(
        facilities[
            "borough_analysis"
        ].unique()
    )

    actual_fiscal_years = set(
        budget[
            "fiscal_year"
        ]
        .dropna()
        .astype(int)
        .unique()
    )

    facility_duplicate_groups = int(
        facilities.duplicated(
            subset=[
                "citysignal_agency",
                "borough_analysis",
            ]
        ).sum()
    )

    budget_duplicate_groups = int(
        budget.duplicated(
            subset=[
                "citysignal_agency",
                "fiscal_year",
            ]
        ).sum()
    )

    total_usable_capacity = int(
        facilities[
            "usable_capacity_facilities"
        ].sum()
    )

    print()
    print(
        "Facilities rows:",
        len(facilities),
    )

    print(
        "Facilities agencies:",
        sorted(
            actual_facility_agencies
        ),
    )

    print(
        "Facilities boroughs:",
        sorted(
            actual_boroughs
        ),
    )

    print(
        "Duplicate agency-borough groups:",
        facility_duplicate_groups,
    )

    print(
        "Usable capacity facilities:",
        total_usable_capacity,
    )

    print()
    print(
        "Budget rows:",
        len(budget),
    )

    print(
        "Budget agencies:",
        sorted(
            actual_budget_agencies
        ),
    )

    print(
        "Fiscal years:",
        sorted(
            actual_fiscal_years
        ),
    )

    print(
        "Duplicate agency-fiscal-year groups:",
        budget_duplicate_groups,
    )

    assert (
        actual_facility_agencies
        == EXPECTED_FACILITY_AGENCIES
    )

    assert (
        actual_budget_agencies
        == EXPECTED_BUDGET_AGENCIES
    )

    assert (
        actual_boroughs
        == EXPECTED_BOROUGHS
    )

    assert (
        actual_fiscal_years
        == EXPECTED_FISCAL_YEARS
    )

    assert facility_duplicate_groups == 0
    assert budget_duplicate_groups == 0

    # Capacity is intentionally not used.
    assert total_usable_capacity == 0

    # --------------------------------------------------------
    # Build summaries
    # --------------------------------------------------------

    facility_agency = (
        build_facility_agency_summary(
            facilities.copy()
        )
    )

    facility_borough = (
        build_facility_borough_summary(
            facilities.copy()
        )
    )

    budget_agency_year = (
        build_budget_agency_year_summary(
            budget.copy()
        )
    )

    budget_change = (
        build_budget_change_summary(
            budget.copy()
        )
    )

    # --------------------------------------------------------
    # Save
    # --------------------------------------------------------

    facility_agency.to_csv(
        FACILITY_AGENCY_FILE,
        index=False,
    )

    facility_borough.to_csv(
        FACILITY_BOROUGH_FILE,
        index=False,
    )

    budget_agency_year.to_csv(
        BUDGET_AGENCY_YEAR_FILE,
        index=False,
    )

    budget_change.to_csv(
        BUDGET_TREND_FILE,
        index=False,
    )

    # --------------------------------------------------------
    # Facilities output
    # --------------------------------------------------------

    print()
    print("=" * 80)
    print(
        "FACILITIES CONTEXT BY AGENCY"
    )
    print("=" * 80)

    print(
        facility_agency.to_string(
            index=False
        )
    )

    print()
    print("=" * 80)
    print(
        "HIGHEST FACILITY-COUNT BOROUGH "
        "WITHIN EACH AGENCY"
    )
    print("=" * 80)

    top_borough = (
        facility_borough.loc[
            facility_borough.groupby(
                "citysignal_agency"
            )["facility_count"]
            .idxmax()
        ][
            [
                "citysignal_agency",
                "borough_analysis",
                "facility_count",
                "agency_facility_share_pct",
            ]
        ]
    )

    print(
        top_borough.to_string(
            index=False
        )
    )

    # --------------------------------------------------------
    # Budget output
    # --------------------------------------------------------

    print()
    print("=" * 80)
    print(
        "CURRENT MODIFIED BUDGET "
        "BY AGENCY AND FISCAL YEAR"
    )
    print("=" * 80)

    print(
        budget_agency_year[
            [
                "fiscal_year",
                "citysignal_agency",
                "current_modified_budget_amount",
                "budget_change_pct",
                "current_modified_budget_positions",
                "share_of_core_agency_budget_pct",
            ]
        ].to_string(
            index=False
        )
    )

    print()
    print("=" * 80)
    print(
        "2024 -> 2026 MODIFIED BUDGET CHANGE"
    )
    print("=" * 80)

    print(
        budget_change.to_string(
            index=False
        )
    )

    print()
    print(
        "IMPORTANT CONTEXT NOTES:"
    )

    print(
        "- Facility capacity is not used because "
        "usable capacity is zero for the core mapped agencies."
    )

    print(
        "- HPD has no reliable mapped facilities in the "
        "Facilities context table and is not fabricated."
    )

    print(
        "- Budget values are financial context, not actual spending."
    )

    print(
        "- Fiscal Year is not treated as identical to Calendar Year."
    )

    print(
        "- No causal claim is made between budget/facilities "
        "and service performance."
    )

    print()
    print(
        "Facility agency summary saved to:",
        FACILITY_AGENCY_FILE,
    )

    print(
        "Facility borough summary saved to:",
        FACILITY_BOROUGH_FILE,
    )

    print(
        "Budget agency-year summary saved to:",
        BUDGET_AGENCY_YEAR_FILE,
    )

    print(
        "Budget change summary saved to:",
        BUDGET_TREND_FILE,
    )

    print()
    print("=" * 80)
    print(
        "FACILITIES & BUDGET CONTEXT EDA COMPLETE"
    )
    print("=" * 80)


if __name__ == "__main__":
    main()