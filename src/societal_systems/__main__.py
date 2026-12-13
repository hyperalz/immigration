from __future__ import annotations

import argparse

from .catalog import RAW, fetch_active
from .extract import (
    extract_asylum_support,
    extract_csew,
    extract_ho_spend,
    extract_illegal_entry,
    extract_ltim_ye_march,
    extract_prc_csa,
    extract_prc_csp,
    extract_prison,
    extract_uc_immigration,
    extract_visas,
    extract_hmrc_paye,
    extract_awe,
    extract_dwp_expenditure,
    extract_dfe_pupils,
    extract_dfe_ks4,
    extract_dfe_capacity,
    extract_community_life,
    extract_asylum_la,
    extract_mhclg_homelessness,
    extract_overcrowd_birth,
    extract_tnl_community_fund,
    extract_core_lettings,
    extract_returns_detention,
    extract_safe_legal,
    extract_waiting_lists,
    extract_pipr,
    extract_asylum_claims,
    extract_settlement,
    extract_citizenship,
    extract_hpi,
    extract_migrant_journey,
)
from .extract_places import extract_places
from .harmonize import harmonize


def _extract() -> None:
    extract_prc_csa()
    extract_prc_csp()
    extract_ltim_ye_march()
    extract_prison()
    extract_places()
    extract_csew()
    extract_visas()
    extract_illegal_entry()
    extract_asylum_support()
    extract_asylum_la()
    extract_ho_spend()
    extract_uc_immigration()
    extract_dwp_expenditure()
    extract_hmrc_paye()
    extract_awe()
    extract_dfe_pupils()
    extract_dfe_ks4()
    extract_dfe_capacity()
    extract_community_life()
    extract_mhclg_homelessness()
    extract_overcrowd_birth()
    extract_tnl_community_fund()
    extract_core_lettings()
    extract_returns_detention()
    extract_safe_legal()
    extract_waiting_lists()
    extract_pipr()
    extract_asylum_claims()
    extract_settlement()
    extract_citizenship()
    extract_hpi()
    extract_migrant_journey()


def main() -> None:
    parser = argparse.ArgumentParser(description="Societal Systems data pipeline")
    parser.add_argument(
        "command",
        choices=["fetch", "extract", "align", "build"],
        help="fetch sources, extract series, align, or fetch-if-needed then align",
    )
    args = parser.parse_args()
    if args.command == "fetch":
        fetch_active()
        return
    if args.command == "extract":
        _extract()
        return
    if args.command == "align":
        payload = harmonize()
    else:
        needed = [
            "prc-pfa-mar2013-onwards.ods",
            "prc-csp-mar2021-mar2026.ods",
            "ons-ltim.xlsx",
            "prison-population-2026.ods",
            "prison-population-31-Mar-2026.ods",
            "lad-csp-pfa-april2025.csv",
            "mye-ew-2011-2025.xlsx",
            "census-ts012-ltla.csv",
            "dfe-cin-assessment-factors.zip",
            "csew-sexual-ye-march-2025.xlsx",
            "entry-clearance-visa-outcomes-mar-2026.xlsx",
            "illegal-entry-routes-dataset-mar-2026.xlsx",
            "asylum-support-mar-2026.xlsx",
            "support-local-authority-datasets-mar-2026.xlsx",
            "lad-ctyua-april2025.csv",
            "ho-core-data-2026.xlsx",
            "uc-immigration-to-august-2026.ods",
            "dwp-benefit-expenditure-autumn-2026.ods",
            "hmrc-paye-nationality.ods",
            "ons-awe.csv",
            "dfe-pupils-2025-26.zip",
            "dfe-ks4-2024-25.zip",
            "dfe-ks4-2025-26.zip",
            "dfe-school-capacity-2024-25.zip",
            "community-life-survey-2024-25.ods",
            "community-engagement-survey-2025-26-neighbourhood.ods",
            "mhclg-homelessness-england-live-tables.ods",
            "mhclg-homelessness-la-jan-mar.ods",
            "mhclg-core-tenants-2024-25.ods",
            "mhclg-live-table-600.ods",
            "ons-pipr-monthly.xlsx",
            "uk-hpi-full.csv",
            "asylum-claims-datasets-mar-2026.xlsx",
            "asylum-claims-awaiting-decision-datasets-mar-2026.xlsx",
            "settlement-datasets-mar-2026.xlsx",
            "citizenship-datasets-mar-2026.xlsx",
            "migrant-journey-detailed-datasets-2025.xlsx",
            "migrant-journey-summary-tables-2025.ods",
            "ho-returns-datasets-mar-2026.xlsx",
            "ho-detention-datasets-mar-2026.xlsx",
            "ho-safe-legal-routes-mar-2026.ods",
            "ho-resettlement-datasets-mar-2026.xlsx",
            "ho-extensions-datasets-mar-2026.xlsx",
            "census-ts052-ltla.csv",
            "ons-overcrowding-household-characteristics-2021.xlsx",
        ]
        missing_tnl = not any((RAW / "tnl-grants").glob("*.xlsx"))
        if any(not (RAW / name).exists() for name in needed) or missing_tnl:
            fetch_active()
        _extract()
        payload = harmonize()
    years = payload["alignment"]["overlap_years"]
    print(f"aligned {len(years)} years ending March {years[0]}–{years[-1]}")
    print("association", payload["association"])


if __name__ == "__main__":
    main()
