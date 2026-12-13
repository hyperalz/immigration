from __future__ import annotations

import csv
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

from .catalog import CANONICAL, RAW, WEB_DATA, norm_force
from .tables import dump_json

STARTER_LEFT = "prc_crime_excl_fraud"
STARTER_RIGHT = "ltim_net"

PAIRS = [
    {
        "id": "crime_vs_migration",
        "x": "ltim_net",
        "y": "prc_crime_excl_fraud",
        "title": "Recorded crime × net migration",
        "why": "All police-recorded crime except fraud. Fraud is collected separately. Matching year-to-year changes is still not a cause.",
    },
    {
        "id": "violence_vs_migration",
        "x": "ltim_net",
        "y": "prc_violence",
        "title": "Violence × net migration",
        "why": "The largest harm group inside recorded crime. Still recording, not prevalence.",
    },
    {
        "id": "theft_vs_migration",
        "x": "ltim_net",
        "y": "prc_theft",
        "title": "Theft × net migration",
        "why": "The other large volume group. If crime ‘went up’, theft often did the opposite.",
    },
    {
        "id": "sexual_vs_migration",
        "x": "ltim_net",
        "y": "prc_sexual_all",
        "title": "Sexual offences × net migration",
        "why": "All police-recorded sexual offences, any age. Matching year-to-year changes is still not a cause.",
    },
    {
        "id": "csew_vs_migration",
        "x": "ltim_net",
        "y": "csew_sexual_assault",
        "title": "Adult sexual assault × net migration",
        "why": "Crime Survey prevalence among adults 16–59, not a police count and not children.",
    },
    {
        "id": "rape_vs_migration",
        "x": "ltim_net",
        "y": "prc_rape_adult",
        "title": "Recorded rape × net migration",
        "why": "Police-recorded rape of a person aged 16+. Recording, not the Crime Survey, and not convictions.",
        "chapter": "crime",
    },
    {
        "id": "csew_rape_vs_migration",
        "x": "ltim_net",
        "y": "csew_rape",
        "title": "Crime Survey rape × net migration",
        "why": "Share of adults 16–59 who say they were raped in the last year, whether or not they told the police. Not a court finding.",
        "chapter": "crime",
    },
    {
        "id": "csa_vs_migration",
        "x": "ltim_net",
        "y": "prc_csa_contact",
        "title": "Child sexual offences × net migration",
        "why": "The child-named subset of sexual offences. Matching year-to-year changes is still not a cause.",
    },
    {
        "id": "csa_vs_sex_prison",
        "x": "prc_csa_contact",
        "y": "oms_prison_sexual_sentenced",
        "title": "Child sexual offences × sex-offence prisoners",
        "why": "Same broad subject, different stage: police records versus people already in prison. A delay is normal.",
    },
    {
        "id": "migration_vs_fno",
        "x": "ltim_net",
        "y": "oms_prison_foreign",
        "title": "Net migration × non-British prisoners",
        "why": "Arrivals this year versus people already in prison who are not British. Those are not the same thing as ‘illegal immigration’.",
    },
    {
        "id": "prison_vs_sex_prison",
        "x": "oms_prison_total",
        "y": "oms_prison_sexual_sentenced",
        "title": "All prisoners × sex-offence prisoners",
        "why": "Does the sex-crime prison count just follow the size of the whole prison population?",
    },
    {
        "id": "csa_vs_cin",
        "x": "prc_csa_contact",
        "y": "dfe_cin_sexual_abuse",
        "title": "Police-recorded CSA × children assessed with sexual abuse",
        "why": "Police records versus children’s social care in England. Same subject, different door into the system.",
    },
    {
        "id": "csa_vs_cin_cse",
        "x": "prc_csa_contact",
        "y": "dfe_cin_cse",
        "title": "Police-recorded CSA × children assessed with CSE",
        "why": "Exploitation is a factor, not a subset you can add to sexual abuse. Children can have both.",
    },
    {
        "id": "csa_vs_cpp",
        "x": "prc_csa_contact",
        "y": "dfe_cpp_sexual",
        "title": "Police-recorded CSA × child protection plans (sexual)",
        "why": "A later social-care stage: children starting a plan whose initial category is sexual abuse.",
    },
    {
        "id": "csa_vs_csew",
        "x": "prc_csa_contact",
        "y": "csew_sexual_assault",
        "title": "Police-recorded CSA × adult sexual-assault prevalence",
        "why": "Recording versus the Crime Survey. CSEW is adults 16–59, not children. If they diverge, recording is a suspect.",
    },
    {
        "id": "migration_vs_visas",
        "x": "ltim_net",
        "y": "ho_visas_non_visit",
        "title": "Net migration × legal visa grants",
        "why": "ONS long-term flows versus Home Office entry-clearance grants. Visas are not net migration and not a resident stock.",
    },
    {
        "id": "migration_vs_detections",
        "x": "ltim_net",
        "y": "ho_illegal_entry",
        "title": "Net migration × detected illegal entry",
        "why": "Detections on or shortly after arrival, not the stock of people here without permission.",
        "chapter": "crime",
    },
    {
        "id": "asylum_vs_migration",
        "x": "ltim_net",
        "y": "ho_asylum_supported",
        "title": "Net migration × people on asylum support",
        "why": "Long-term net migration versus people housed or given subsistence by the Home Office at 31 March. Not a tax total.",
        "chapter": "money",
    },
    {
        "id": "asylum_vs_detections",
        "x": "ho_illegal_entry",
        "y": "ho_asylum_supported",
        "title": "Detected illegal entry × people on asylum support",
        "why": "Some asylum claimants arrived on small boats; some first entered on a visa. Support is not the illegal-population stock.",
        "chapter": "money",
    },
    {
        "id": "returns_vs_detections",
        "x": "ho_illegal_entry",
        "y": "ho_returns_total",
        "title": "Detected illegal entry × returns from the UK",
        "why": "Detections on or shortly after arrival versus enforced plus voluntary returns from inside the UK. Port refusals never entered, so they are not this total. Neither series is the stock of people here without permission.",
        "chapter": "money",
    },
    {
        "id": "returns_vs_migration",
        "x": "ltim_net",
        "y": "ho_returns_total",
        "title": "Net migration × returns from the UK",
        "why": "Long-term net migration versus returns from inside the UK. A return is an outflow of people who were here, not a stock, and not a port refusal.",
        "chapter": "money",
    },
    {
        "id": "detention_vs_detections",
        "x": "ho_illegal_entry",
        "y": "ho_detention_stock",
        "title": "Detected illegal entry × people in detention at 31 March",
        "why": "A flow of detections versus a stock of people held that day. They are not the same object and cannot be subtracted.",
        "chapter": "money",
    },
    {
        "id": "uk_jobs_vs_migration",
        "x": "ltim_net",
        "y": "hmrc_paye_uk",
        "title": "Net migration × UK-national payroll jobs",
        "why": "PAYE employments with UK nationality at National Insurance registration. Jobs, not people, and not immigration status.",
        "chapter": "work",
    },
    {
        "id": "nonuk_jobs_vs_migration",
        "x": "ltim_net",
        "y": "hmrc_paye_nonuk",
        "title": "Net migration × non-UK-national payroll jobs",
        "why": "EU plus non-EU nationality at NI registration. Naturalisation is not updated, so non-UK runs high.",
        "chapter": "work",
    },
    {
        "id": "wages_vs_migration",
        "x": "ltim_net",
        "y": "awe_real_regular",
        "title": "Net migration × real regular weekly pay",
        "why": "Whole-economy Average Weekly Earnings in real terms, Great Britain. Not pay by immigration status.",
        "chapter": "work",
    },
    {
        "id": "work_visas_vs_migration",
        "x": "ltim_net",
        "y": "ho_visas_work",
        "title": "Net migration × work visa grants",
        "why": "Entry-clearance work visas granted. Not net migration and not a count of people in work.",
        "chapter": "work",
    },
    {
        "id": "study_vs_migration",
        "x": "ltim_net",
        "y": "ho_visas_study",
        "title": "Net migration × study visa grants",
        "why": "Entry-clearance study visas granted. A flow of permissions, not students on campus, and not net migration.",
        "chapter": "work",
    },
    {
        "id": "family_vs_migration",
        "x": "ltim_net",
        "y": "ho_visas_family",
        "title": "Net migration × family visa grants",
        "why": "Entry-clearance family visas granted. The Home Office family group, not a household count, and not student dependants split out.",
        "chapter": "work",
    },
    {
        "id": "hum_out_vs_migration",
        "x": "ltim_net",
        "y": "ho_hum_out_of_country",
        "title": "Net migration × safe and legal routes, people coming",
        "why": "Out-of-country humanitarian grants and resettlement arrivals. Not in-country extensions, not asylum hotels, and not illegal entry.",
        "chapter": "work",
    },
    {
        "id": "hum_ext_vs_migration",
        "x": "ltim_net",
        "y": "ho_hum_extensions",
        "title": "Net migration × humanitarian extensions in the UK",
        "why": "In-country grants for people already here, mostly Ukraine Permission Extension in 2026. Not arrivals.",
        "chapter": "work",
    },
    {
        "id": "fno_vs_detections",
        "x": "ho_illegal_entry",
        "y": "ho_returns_fno",
        "title": "Detected illegal entry × foreign national offender returns",
        "why": "Detections on or shortly after arrival versus returns of people who are not British citizens and have a conviction. Not the same people, and FNO returns include port refusals.",
        "chapter": "money",
    },
    {
        "id": "fno_vs_returns",
        "x": "ho_returns_total",
        "y": "ho_returns_fno",
        "title": "Returns from the UK × foreign national offender returns",
        "why": "Returns from inside the UK are enforced plus voluntary. FNO returns also include port. Nationality and a conviction, not a slice of the other total.",
        "chapter": "money",
    },
    {
        "id": "fno_vs_migration",
        "x": "ltim_net",
        "y": "ho_returns_fno",
        "title": "Net migration × foreign national offender returns",
        "why": "Long-term net migration versus FNO returns. A return is not who offended, and not the prison stock of non-British citizens.",
        "chapter": "money",
    },
    {
        "id": "uc_cta_vs_migration",
        "x": "ltim_net",
        "y": "uc_cta",
        "title": "Net migration × Universal Credit, UK/Ireland/right of abode",
        "why": "People on UC with Common Travel Area status, February in Great Britain. Not pounds, and not this year’s arrivals.",
        "chapter": "benefits",
    },
    {
        "id": "uc_other_vs_migration",
        "x": "ltim_net",
        "y": "uc_not_cta",
        "title": "Net migration × Universal Credit, other recorded status",
        "why": "EU settled status, indefinite leave, refugees and other recorded statuses. Not people here illegally.",
        "chapter": "benefits",
    },
    {
        "id": "dwp_bill_vs_migration",
        "x": "ltim_net",
        "y": "dwp_total_spend",
        "title": "Net migration × total benefit expenditure",
        "why": "DWP Table 1a outturn, Great Britain, pounds. Not split by immigration status.",
        "chapter": "benefits",
    },
    {
        "id": "uc_spend_vs_migration",
        "x": "ltim_net",
        "y": "dwp_uc_spend",
        "title": "Net migration × Universal Credit expenditure",
        "why": "The DWP bill for Universal Credit, not a split by who claimed it.",
        "chapter": "benefits",
    },
    {
        "id": "eal_share_vs_migration",
        "x": "ltim_net",
        "y": "dfe_eal_share",
        "title": "Net migration × pupils with English as an additional language",
        "why": "Share of pupils whose first language is other than English, January census, England. A language flag, not immigration status.",
        "chapter": "schools",
    },
    {
        "id": "excess_vs_migration",
        "x": "ltim_net",
        "y": "dfe_capacity_excess",
        "title": "Net migration × pupils in excess of school capacity",
        "why": "Pupils in places that exceed reported capacity, 1 May, England. Not overcrowding, and not a migrant-pupil count.",
        "chapter": "schools",
    },
    {
        "id": "belonging_vs_migration",
        "x": "ltim_net",
        "y": "cls_belonging",
        "title": "Net migration × belonging to the neighbourhood",
        "why": "Share of adults in England who feel they belong very or fairly strongly to their immediate neighbourhood. Not an immigration question.",
        "chapter": "cohesion",
    },
    {
        "id": "get_along_vs_migration",
        "x": "ltim_net",
        "y": "cls_get_along",
        "title": "Net migration × people from different backgrounds get on well",
        "why": "The Community Life cohesion question, continued in the Community and Engagement Survey. Different backgrounds is not immigration status. England, adults 16+.",
        "chapter": "cohesion",
    },
    {
        "id": "trust_vs_migration",
        "x": "ltim_net",
        "y": "cls_trust",
        "title": "Net migration × many neighbours can be trusted",
        "why": "Share who say many people in the neighbourhood can be trusted. Not a migrant-trust series.",
        "chapter": "cohesion",
    },
    {
        "id": "ta_vs_migration",
        "x": "ltim_net",
        "y": "mhclg_ta_households",
        "title": "Net migration × households in temporary accommodation",
        "why": "Long-term net migration versus households English councils were housing in temporary accommodation on 31 March. Households, not people, and not Home Office asylum hotels.",
        "chapter": "housing",
    },
    {
        "id": "duty_vs_migration",
        "x": "ltim_net",
        "y": "mhclg_homeless_duty",
        "title": "Net migration × households owed a homelessness duty",
        "why": "Households assessed as owed a prevention or relief duty in the financial year. A flow of duties, not the 31 March stock, and not immigration status.",
        "chapter": "housing",
    },
    {
        "id": "lets_other_vs_migration",
        "x": "ltim_net",
        "y": "core_lets_other",
        "title": "Net migration × new social lets, lead tenant from outside the UK and EEA",
        "why": "New social lettings in England in the financial year. Nationality of the lead tenant, not immigration status, not people here illegally, and not the waiting-list stock.",
        "chapter": "housing",
    },
    {
        "id": "lets_other_share_vs_migration",
        "x": "ltim_net",
        "y": "core_lets_other_share",
        "title": "Net migration × share of new social lets, lead tenant from outside the UK and EEA",
        "why": "The composition of new lets, not the stock of social tenants. A rising share can sit beside a falling total. Still nationality, not a cause.",
        "chapter": "housing",
    },
    {
        "id": "wait_vs_migration",
        "x": "ltim_net",
        "y": "mhclg_waiting_households",
        "title": "Net migration × households on local authority housing registers",
        "why": "Long-term net migration versus households on English councils’ housing registers at 31 March (1 April for years to 2018). Not unique households still needing a home, not immigration status, and not new social lettings.",
        "chapter": "housing",
    },
    {
        "id": "rent_vs_migration",
        "x": "ltim_net",
        "y": "ons_pipr_rent",
        "title": "Net migration × average private rent",
        "why": "Long-term net migration versus the ONS Price Index of Private Rents average monthly rent in England in March. Achieved rents for new and existing tenancies, not advertised-only, not who pays, and not immigration status.",
        "chapter": "housing",
    },
    {
        "id": "hpi_vs_migration",
        "x": "ltim_net",
        "y": "uk_hpi_england",
        "title": "Net migration × average house price",
        "why": "Long-term net migration versus the UK House Price Index average price in England in March. Homes that sold, not who bought, not private rents, and not immigration status.",
        "chapter": "housing",
    },
    {
        "id": "settlement_vs_migration",
        "x": "ltim_net",
        "y": "ho_settlement_grants",
        "title": "Net migration × settlement grants",
        "why": "Long-term net migration versus Home Office grants of settlement (indefinite leave to remain). A flow of ILR grants, not EU Settlement Scheme status, not citizenship, and not a stock of people living here.",
        "chapter": "work",
    },
    {
        "id": "citizenship_vs_migration",
        "x": "ltim_net",
        "y": "ho_citizenship_grants",
        "title": "Net migration × citizenship grants",
        "why": "Long-term net migration versus grants of British citizenship. A flow of grants, not a stock of citizens, and not settlement.",
        "chapter": "work",
    },
    {
        "id": "mj_settlement_vs_migration",
        "x": "ltim_net",
        "y": "ho_mj_settlement",
        "title": "Net migration × migrant-journey settlement grants",
        "why": "Long-term net migration (year ending March) versus people granted settlement in the calendar year, from the migrant-journey file. Calendar year is not year ending March. This is not this year’s arrivals, and it will not match the year-ending-March settlement extract.",
        "chapter": "work",
    },
    {
        "id": "asylum_claims_vs_migration",
        "x": "ltim_net",
        "y": "ho_asylum_claims",
        "title": "Net migration × people claiming asylum",
        "why": "Long-term net migration versus people raising an asylum claim in the year. Claims are a flow. They are not people on support, not hotels, and not the backlog stock.",
        "chapter": "money",
    },
    {
        "id": "asylum_claims_vs_detections",
        "x": "ho_illegal_entry",
        "y": "ho_asylum_claims",
        "title": "Detected illegal entry × people claiming asylum",
        "why": "Some people who claim asylum were detected on arrival; some first entered on a visa. These are different Home Office clocks on the same year-ending-March axis, not the same people.",
        "chapter": "money",
    },
    {
        "id": "tnl_refugee_vs_migration",
        "x": "ltim_net",
        "y": "tnl_refugee_gbp",
        "title": "Net migration × Lottery grants naming refugees, asylum or migrants",
        "why": "Community Fund awards whose title, description or recipient name matches that filter. Pounds to organisations already in the UK, not people arriving, and not a cause.",
        "chapter": "grants",
    },
    {
        "id": "tnl_total_vs_migration",
        "x": "ltim_net",
        "y": "tnl_grants_gbp",
        "title": "Net migration × all Community Fund grants",
        "why": "The whole Community Fund award flow. Still pounds, not immigration, and not the Home Office asylum bill.",
        "chapter": "grants",
    },
]

PATTERNS = [
    {
        "id": "crime_mix",
        "layer": "overall",
        "title": "Recorded crime is not one climb.",
        "why": "Violence rose. Theft fell, then recovered. Sexual offences rose harder than the total. A single ‘crime went up’ line hides that mix. Fraud is left out of the total because it is collected separately.",
        "index_year": "2013",
        "series_ids": ["prc_crime_excl_fraud", "prc_violence", "prc_theft", "prc_sexual_all"],
    },
    {
        "id": "doors",
        "layer": "csa",
        "title": "Police recording climbed. Two social-care counts fell.",
        "why": "Year-to-year wiggles can still match while the long runs go opposite ways. These are different doors into the system, not one prevalence series. CSE is not added to sexual abuse.",
        "index_year": "2016",
        "series_ids": [
            "prc_csa_contact",
            "dfe_cin_sexual_abuse",
            "dfe_cin_cse",
            "dfe_cpp_sexual",
        ],
    },
    {
        "id": "recording",
        "layer": "sexual",
        "title": "Police recording climbed. Adult survey prevalence did not.",
        "why": "Sexual offences here are all ages. CSA is the child-named subset. The Crime Survey is adults aged 16–59, not children. If recorded crime more than doubles and survey prevalence barely moves, recording and reporting are in the mix. A hole in 2021–22 is the paused survey, not a zero year.",
        "index_year": "2013",
        "series_ids": ["prc_sexual_all", "prc_csa_contact", "csew_sexual_assault"],
    },
    {
        "id": "rape_stages",
        "layer": "sexual",
        "title": "Recorded rape climbed. The adult survey of rape did not climb with it.",
        "why": "Recorded rape is police writing-down of rape of a person aged 16+. The Crime Survey is the share of adults 16–59 who say they were raped in the last year, whether or not they told the police. A hole in 2021–22 is the paused survey. Neither series is convictions, and neither names the offender’s immigration status.",
        "index_year": "2013",
        "series_ids": ["prc_rape_adult", "csew_rape"],
    },
    {
        "id": "inflows",
        "layer": "overall",
        "title": "Visa grants and net migration share a spike. Detections are a different object.",
        "why": "Legal grants are not long-term net migration, and detections are not the stock of people here without permission. Indexed from 2019, the first complete March year for detections.",
        "index_year": "2019",
        "series_ids": ["ltim_net", "ho_visas_non_visit", "ho_illegal_entry"],
    },
    {
        "id": "asylum_support",
        "layer": "housing",
        "title": "People on Home Office asylum support climbed. That is not council housing.",
        "why": "A stock at 31 March: Section 95, 98 and 4. Most are in Home Office housing. Indexed from 2014. Detections are a flow of people found on or shortly after arrival, not this stock. Hotels are a later label.",
        "index_year": "2014",
        "series_ids": ["ho_asylum_supported", "ltim_net"],
    },
    {
        "id": "asylum_hotels",
        "layer": "housing",
        "title": "Hotel use peaked, then fell. People on support did not disappear.",
        "why": "Hotels are ‘Contingency Accommodation - Hotel’ from 2023. Earlier years do not use that label, so this is not ‘zero hotels before 2023’.",
        "index_year": "2023",
        "series_ids": ["ho_asylum_hotels", "ho_asylum_supported"],
    },
    {
        "id": "asylum_package",
        "layer": "housing",
        "title": "Most people on support are in Home Office housing. Subsistence-only is the small leftover.",
        "why": "Dispersal is contracted housing. Subsistence only is a cash allowance without a Home Office house — those people are not on a free-utilities package. Hotels are a later label, in the panel above. Indexed from 2014. This is not Universal Credit, and not a gas or electricity series.",
        "index_year": "2014",
        "series_ids": ["ho_asylum_dispersal", "ho_asylum_subsistence", "ho_asylum_supported"],
    },
    {
        "id": "ho_spend",
        "layer": "spend",
        "title": "Asylum support is a large Home Office bill. It is not all UK tax.",
        "why": "Resource DEL outturn in £ million. ASRA is asylum support, resettlement and accommodation — not hotels only. Enforcement and Border Force are separate lines from 2023-24 after a reorganisation. Indexed from 2024, the first ASRA year.",
        "index_year": "2024",
        "series_ids": ["ho_asra_spend", "ho_enforcement_spend", "ho_border_force_spend", "ho_resource_del"],
    },
    {
        "id": "returns_flow",
        "layer": "returns",
        "title": "Returns from the UK are a real outflow. They are not detections, and not the stock of people here illegally.",
        "why": "Enforced plus voluntary returns from inside the UK. Port refusals are people who never entered, left off this panel. Detections are a different flow: people found on or shortly after arrival. Indexed from 2019, the first complete March year for detections. Still not a cause, and still not an unauthorised-population stock.",
        "index_year": "2019",
        "series_ids": ["ho_illegal_entry", "ho_returns_total", "ho_returns_enforced"],
    },
    {
        "id": "detention_stock",
        "layer": "detention",
        "title": "The detention estate on 31 March is a small stock, not the year’s flow.",
        "why": "People held in the detention estate or in prisons under immigration powers that day. Not a return, and not people entering detention in the year. Indexed from 2013.",
        "index_year": "2013",
        "series_ids": ["ho_detention_stock"],
    },
    {
        "id": "detention_entering",
        "layer": "detention",
        "title": "People entering detention in the year is a flow. The 31 March count is a stock.",
        "why": "Different unit from the panel above. A large entering flow can sit beside a small end-of-year stock. Indexed from 2013.",
        "index_year": "2013",
        "series_ids": ["ho_detention_entering"],
    },
    {
        "id": "uc_status",
        "layer": "caseload",
        "title": "Most people on Universal Credit are British, Irish, or have right of abode.",
        "why": "People, not pounds. Great Britain. February each year, lined up with year ending March. ‘Not CTA’ is everyone with a recorded status other than UK/Ireland/right of abode — including EU settled status and indefinite leave. It is not people here illegally.",
        "index_year": "2023",
        "series_ids": ["uc_cta", "uc_not_cta", "uc_refugee", "uc_euss"],
    },
    {
        "id": "uc_share",
        "layer": "caseload",
        "title": "The CTA share of Universal Credit stayed high as the caseload grew.",
        "why": "Share of people with a recorded status. Not pounds. Indexed from 2023, the first February in the file.",
        "index_year": "2023",
        "series_ids": ["uc_cta_share", "uc_not_cta_share"],
    },
    {
        "id": "dwp_bill",
        "layer": "bill",
        "title": "The benefits bill is mostly State Pension. Universal Credit is the working-age object we can split by status — as people, not pounds.",
        "why": "Outturn, £ million, Great Britain. Not by immigration status. Forecasts are left out. Last complete year is 2024-25. Universal Credit and PIP are left off this indexed panel because they are rollouts, not a migrant split. Indexed from 2015.",
        "index_year": "2015",
        "series_ids": ["dwp_total_spend", "dwp_pension_spend"],
    },
    {
        "id": "paye_jobs",
        "layer": "jobs",
        "title": "UK-national payroll jobs did not collapse as non-UK jobs rose.",
        "why": "PAYE employments, March each year. Nationality at National Insurance registration, not immigration status. EU and non-EU are HMRC aggregates. Indexed from 2015, the first March in the file. COVID is a hole in 2021, not a social law.",
        "index_year": "2015",
        "series_ids": ["hmrc_paye_uk", "hmrc_paye_eu", "hmrc_paye_noneu", "hmrc_paye_nonuk"],
    },
    {
        "id": "wages",
        "layer": "wages",
        "title": "Real weekly pay moved. Median payroll pay rose in cash for UK and non-EU alike.",
        "why": "Average Weekly Earnings are the whole economy, Great Britain, not a migrant wage. HMRC medians are monthly pay on payroll, by nationality at NI registration. Indexed from 2015.",
        "index_year": "2015",
        "series_ids": ["awe_real_regular", "hmrc_median_uk", "hmrc_median_noneu"],
    },
    {
        "id": "work_visas",
        "layer": "visas",
        "title": "Work visa grants spiked, then fell. That is not the payroll stock.",
        "why": "Entry-clearance work visas are a flow of permissions. PAYE non-EU employments are jobs already on payroll. Indexed from 2015.",
        "index_year": "2015",
        "series_ids": ["ho_visas_work", "hmrc_paye_noneu", "ltim_net"],
    },
    {
        "id": "legal_routes",
        "layer": "routes",
        "title": "Study visa grants spiked, then fell. Family is the smaller route.",
        "why": "Entry-clearance grants, United Kingdom, year ending March. Study and family are Home Office visa type groups, not people living here, not a campus headcount, and not net migration. This file does not split main applicants from dependants. Indexed from 2015, with the work-visa panel.",
        "index_year": "2015",
        "series_ids": ["ho_visas_study", "ho_visas_family", "ho_visas_work", "ltim_net"],
    },
    {
        "id": "hum_out",
        "layer": "hum",
        "title": "Ukraine and Hong Kong out-of-country grants peaked, then fell. That is people coming, not extensions.",
        "why": "Out-of-country humanitarian offers: Ukraine visa grants, BN(O) visa grants, plus resettlement arrivals and refugee family reunion. Indexed from 2023, the first complete March year of the Ukraine schemes. In-country extensions are a different object, in the panel below. Not asylum hotels, and not illegal entry.",
        "index_year": "2023",
        "series_ids": ["ho_hum_out_of_country", "ho_hum_ukraine_out", "ho_hum_bno_out", "ltim_net"],
    },
    {
        "id": "hum_ext",
        "layer": "hum",
        "title": "Humanitarian extensions jumped in 2026. Those people were already here.",
        "why": "In-country grants of further leave on Ukraine schemes and the BN(O) route. Ukraine Permission Extension from 2025 is the 2026 spike. Not arrivals, not the out-of-country total above, and not a count of people living here. Indexed from 2023.",
        "index_year": "2023",
        "series_ids": ["ho_hum_extensions", "ho_hum_ukraine_ext"],
    },
    {
        "id": "settlement_grants",
        "layer": "status",
        "title": "Settlement grants are people given indefinite leave, not this year’s arrivals.",
        "why": "Home Office grants of settlement (ILR), year ending March. Main applicants, dependants, and the residual ‘All’ type. Not EU Settlement Scheme status, not citizenship, and not a stock of people living here. Indexed from 2021, the first complete March year in this extract.",
        "index_year": "2021",
        "series_ids": ["ho_settlement_grants", "ltim_net"],
    },
    {
        "id": "citizenship_grants",
        "layer": "status",
        "title": "Citizenship grants are a later permission, not settlement and not arrivals.",
        "why": "Grants of British citizenship, naturalisation and registration, year ending March. A flow of grants, not a stock of citizens. Indexed from 2013.",
        "index_year": "2013",
        "series_ids": ["ho_citizenship_grants", "ltim_net"],
    },
    {
        "id": "mj_settlement",
        "layer": "journey",
        "title": "Settlement in the migrant-journey file is who later got indefinite leave, by the route they first entered on.",
        "why": "Calendar year, not year ending March. People granted settlement in that year, split by the first leave on their journey. Not this year’s visa grants, not net migration, and not the year-ending-March settlement extract. Indexed from 2013.",
        "index_year": "2013",
        "series_ids": ["ho_mj_settlement", "ho_mj_settlement_work", "ho_mj_settlement_family", "ho_mj_settlement_study", "ho_mj_settlement_asylum", "ho_mj_journeys"],
    },
    {
        "id": "mj_five_year",
        "layer": "journey",
        "title": "Five years on, a large share of each cohort’s leave has expired. That is not a count of people still here.",
        "why": "Status at the end of the calendar year for journeys that began five years earlier. Expired means the last recorded leave ran out with no further grant within 12 months. Valid leave and ILR do not confirm the person is in the UK. Indexed from 2018.",
        "index_year": "2018",
        "series_ids": ["ho_mj_expired_share_5y", "ho_mj_ilr_share_5y", "ho_mj_valid_share_5y"],
    },
    {
        "id": "fno_returns",
        "layer": "fno",
        "title": "Foreign national offender returns recovered from a COVID trough. That is nationality, not who offended.",
        "why": "People who are not British citizens and have a conviction, returned from the UK. The total includes enforced, voluntary and port, so it is not a slice of returns from inside the UK. Not the 31 March prison stock of non-British citizens, and not the unauthorised population. Indexed from 2013.",
        "index_year": "2013",
        "series_ids": ["ho_returns_fno", "ho_returns_total"],
    },
    {
        "id": "house_prices",
        "layer": "prices",
        "title": "England house prices rose. That is sold-home prices, not rents and not waiting lists.",
        "why": "HM Land Registry UK House Price Index for England, March snapshot each year. Average price of homes that sold, not asking prices, not rents, and not a stock of homes. Indexed from 2015, the first overlapping year with the rent series. The place scatter is local authorities; the national line is England.",
        "index_year": "2015",
        "series_ids": ["uk_hpi_england", "ltim_net"],
    },
    {
        "id": "asylum_claims_flow",
        "layer": "claims",
        "title": "Asylum claims and initial decisions are a different object from support and hotels.",
        "why": "Applications (main applicants plus dependants) and initial decisions, year ending March. Protection grants are the grant-of-protection slice of those decisions. Not people in hotels, not the support bill, and not the 31 March backlog. Indexed from 2013.",
        "index_year": "2013",
        "series_ids": ["ho_asylum_claims", "ho_asylum_decisions", "ho_asylum_protection"],
    },
    {
        "id": "asylum_backlog_stock",
        "layer": "claims",
        "title": "The asylum backlog is people waiting for a decision on 31 March, not this year’s claims.",
        "why": "Cases awaiting an initial decision or further review at 31 March. A stock, not the claims flow above, not hotel occupancy, and not people on support. Indexed from 2013.",
        "index_year": "2013",
        "series_ids": ["ho_asylum_backlog", "ho_asylum_claims"],
    },
    {
        "id": "eal_language",
        "layer": "language",
        "title": "English as an additional language rose slowly. That is a language flag, not immigration.",
        "why": "Share of pupils, January census, England. Independent schools are excluded. Language data before 2017/18 covered compulsory school age only, so this panel starts in 2018. DfE says this is not a good proxy for recent immigration.",
        "index_year": "2018",
        "series_ids": ["dfe_eal_share", "dfe_eal_headcount"],
    },
    {
        "id": "school_capacity",
        "layer": "capacity",
        "title": "Pupils in excess of capacity are a small leftover. Unfilled places are larger.",
        "why": "Mainstream state-funded primary and secondary, 1 May, England. Excess is not overcrowding. 2020 is missing because the survey was cancelled. Indexed from 2013.",
        "index_year": "2013",
        "series_ids": ["dfe_capacity_excess", "dfe_capacity_on_roll"],
    },
    {
        "id": "ks4_language",
        "layer": "exams",
        "title": "Pupils with English as an additional language scored higher on Attainment 8.",
        "why": "State-funded schools, England. First language is not immigration status. 2020–2022 exams were disrupted; 2019 is the last pre-COVID year on this panel. Grade boundaries moved.",
        "index_year": "2019",
        "series_ids": ["dfe_ks4_att8_eal", "dfe_ks4_att8_english"],
    },
    {
        "id": "cls_belonging",
        "layer": "belonging",
        "title": "Belonging to the neighbourhood stayed around six in ten.",
        "why": "Adults 16+ in England. Very or fairly strongly. 2023 is missing because 2022/23 was not published on this timeseries. Method and questionnaire changes mean this is related years, not one clean run.",
        "index_year": "2019",
        "series_ids": ["cls_belonging"],
    },
    {
        "id": "cls_backgrounds",
        "layer": "backgrounds",
        "title": "Most people still say different backgrounds get on well in their area.",
        "why": "The official cohesion question. It is not about immigration, visas, or people here without permission. People who say everyone locally is from the same background are excluded from this percentage.",
        "index_year": "2019",
        "series_ids": ["cls_get_along"],
    },
    {
        "id": "cls_trust",
        "layer": "trust",
        "title": "About four in ten say many people in the neighbourhood can be trusted.",
        "why": "Neighbourhood trust, not trust in migrants. England, adults 16+. The same 2023 hole as the other headlines. 2025/26 is the Community and Engagement Survey.",
        "index_year": "2019",
        "series_ids": ["cls_trust"],
    },
    {
        "id": "ta_stock",
        "layer": "ta",
        "title": "Households in temporary accommodation climbed. That is not asylum hotels.",
        "why": "A 31 March stock of households English councils were housing under a homelessness duty. Indexed from 2019, the first March after H-CLIC replaced P1E. Not Home Office asylum support, not social lettings, and not immigration status.",
        "index_year": "2019",
        "series_ids": ["mhclg_ta_households", "ltim_net"],
    },
    {
        "id": "homeless_duty",
        "layer": "duty",
        "title": "Households owed a homelessness duty also rose. That is a flow of assessments, not the stock in temporary accommodation.",
        "why": "Prevention or relief duty owed in the financial year ending March, England. H-CLIC from 2018/19. Not who caused homelessness, and not a migrant-household count.",
        "index_year": "2019",
        "series_ids": ["mhclg_homeless_duty"],
    },
    {
        "id": "core_lets",
        "layer": "lets",
        "title": "UK nationals still get most new social lets. The rest-of-world share rose.",
        "why": "New lettings in England, financial year ending March. Nationality of the lead tenant: UK, EEA, or all other countries. That is not immigration status, not people here illegally, and not the waiting-list stock. Indexed from 2013. A rising share can sit beside fewer total lets.",
        "index_year": "2013",
        "series_ids": ["core_lets_uk_share", "core_lets_other_share", "ltim_net"],
    },
    {
        "id": "waiting_list",
        "layer": "wait",
        "title": "Housing waiting lists climbed from a trough. That is not unique need, and not immigration status.",
        "why": "Households on local authority housing registers at 31 March, England. Indexed from 2019, after the Localism Act 2011 had already let councils set qualification criteria and cut the list. Years to 2018 are 1 April, not 31 March. A household can sit on more than one register. Council tenants seeking a transfer are left off; tenants of other social landlords who want to move are counted. Not new social lettings, and not temporary accommodation.",
        "index_year": "2019",
        "series_ids": ["mhclg_waiting_households", "ltim_net"],
    },
    {
        "id": "private_rents",
        "layer": "rent",
        "title": "Private rents in England climbed. That is a market price, not who pays.",
        "why": "ONS Price Index of Private Rents, average monthly rent in March, England. New and existing tenancies. Indexed from 2015, the first March in the file. Not advertised-only listings, not Scotland or Northern Ireland, not visa status, and not people here illegally.",
        "index_year": "2015",
        "series_ids": ["ons_pipr_rent", "ltim_net"],
    },
    {
        "id": "tnl_grants",
        "layer": "lottery",
        "title": "Community Fund awards are not the same object as net migration.",
        "why": "Pounds granted by the National Lottery Community Fund, year ending March. The refugee-named slice is our filter on title, description and recipient name — like offence-code grouping, not an official refugee-grant flag. Indexed from 2013. Not visas, not Home Office asylum support, and not a cause.",
        "index_year": "2013",
        "series_ids": ["tnl_grants_gbp", "tnl_refugee_gbp", "ltim_net"],
    },
]


def _index_at(values: list[float | None], years: list[str], year: str) -> list[float | None]:
    try:
        base = values[years.index(year)]
    except ValueError:
        return [None] * len(values)
    if base is None or base == 0:
        return [None] * len(values)
    return [None if v is None else round(100.0 * v / base, 1) for v in values]


def _last_present(values: list[float | None], years: list[str]) -> tuple[str, float] | None:
    for year, value in zip(reversed(years), reversed(values)):
        if value is not None:
            return year, value
    return None


def _pattern_payload(spec: dict, series_out: list[dict], years: list[str]) -> dict | None:
    by_id = {row["id"]: row for row in series_out}
    rows = []
    for series_id in spec["series_ids"]:
        src = by_id.get(series_id)
        if not src:
            return None
        indexed = _index_at(src["values"], years, spec["index_year"])
        if all(v is None for v in indexed):
            return None
        try:
            start = src["values"][years.index(spec["index_year"])]
        except ValueError:
            return None
        end = _last_present(src["values"], years)
        if start is None or end is None:
            return None
        end_year, end_value = end
        rows.append(
            {
                "id": series_id,
                "short": src["short"],
                "unit": src["unit"],
                "start": start,
                "end": end_value,
                "end_year": end_year,
                "change_pct": round(100.0 * (end_value - start) / abs(start), 1),
                "index": indexed,
            }
        )
    return {**spec, "rows": rows}


def _detrend(values: list[float | None], years: list[str]) -> list[float | None]:
    paired = [(int(year), value) for year, value in zip(years, values) if value is not None]
    if len(paired) < 5:
        return [None] * len(values)
    xs = [p[0] for p in paired]
    ys = [p[1] for p in paired]
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    denom = sum((x - mean_x) ** 2 for x in xs)
    if denom == 0:
        return [None] * len(values)
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denom
    intercept = mean_y - slope * mean_x
    out: list[float | None] = []
    for year, value in zip(years, values):
        if value is None:
            out.append(None)
        else:
            out.append(value - (intercept + slope * int(year)))
    return out


def _rolling(xs: list[float | None], ys: list[float | None], window: int = 5) -> list[float | None]:
    out: list[float | None] = [None] * len(xs)
    for end in range(window, len(xs) + 1):
        out[end - 1] = _pearson(xs[end - window : end], ys[end - window : end])
    return out


def _lagged(xs: list[float | None], ys: list[float | None]) -> dict[str, float | None]:
    lags = {}
    for lag in range(-2, 3):
        if lag == 0:
            lags["0"] = _pearson(xs, ys)
        elif lag > 0:
            lags[str(lag)] = _pearson(xs[:-lag], ys[lag:])
        else:
            lags[str(lag)] = _pearson(xs[-lag:], ys[:lag])
    return lags


def _pair_payload(pair: dict, values_map: dict[str, list[float | None]], years: list[str]) -> dict | None:
    x_id, y_id = pair["x"], pair["y"]
    if x_id not in values_map or y_id not in values_map:
        return None
    xs = values_map[x_id]
    ys = values_map[y_id]
    x_yoy = _yoy(xs)
    y_yoy = _yoy(ys)
    return {
        **pair,
        "levels_r": _pearson(xs, ys),
        "yoy_r": _pearson(x_yoy, y_yoy),
        "spearman_yoy": _spearman(x_yoy, y_yoy),
        "same_direction": _concordance(x_yoy, y_yoy),
        "detrended_r": _pearson(_detrend(xs, years), _detrend(ys, years)),
        "rolling_5y_r": _rolling(x_yoy, y_yoy, 5),
        "lags_yoy": _lagged(x_yoy, y_yoy),
        "chapter": pair.get("chapter") or "crime",
        "note": "Rolling r uses a five-year window ending in that year. Detrended r removes a straight time trend from each series first. A lag of +1 means Y moves a year after X.",
    }


def _load(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _index(values: list[float | None]) -> list[float | None]:
    base = next((v for v in values if v is not None), None)
    if not base:
        return values
    return [None if v is None else round(100.0 * v / base, 1) for v in values]


def _yoy(values: list[float | None]) -> list[float | None]:
    out: list[float | None] = [None]
    for prev, cur in zip(values, values[1:]):
        if prev is None or cur is None:
            out.append(None)
        else:
            out.append(cur - prev)
    return out


def _pct_change(values: list[float | None]) -> list[float | None]:
    out: list[float | None] = [None]
    for prev, cur in zip(values, values[1:]):
        if prev is None or cur is None or prev == 0:
            out.append(None)
        else:
            out.append(round(100.0 * (cur - prev) / abs(prev), 1))
    return out


def _zscores(values: list[float | None]) -> list[float | None]:
    nums = [v for v in values if v is not None]
    if len(nums) < 3 or statistics.pstdev(nums) == 0:
        return [None] * len(values)
    mean = statistics.mean(nums)
    sd = statistics.pstdev(nums)
    return [None if v is None else round((v - mean) / sd, 2) for v in values]


def _ranks(vals: list[float]) -> list[float]:
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    ranks = [0.0] * len(vals)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def _spearman(xs: list[float | None], ys: list[float | None]) -> float | None:
    paired = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if len(paired) < 5:
        return None
    rx = _ranks([p[0] for p in paired])
    ry = _ranks([p[1] for p in paired])
    if statistics.pstdev(rx) == 0 or statistics.pstdev(ry) == 0:
        return None
    return round(statistics.correlation(rx, ry), 3)


def _concordance(xs: list[float | None], ys: list[float | None]) -> float | None:
    same = 0
    n = 0
    for a, b in zip(xs, ys):
        if a is None or b is None or a == 0 or b == 0:
            continue
        n += 1
        if (a > 0 and b > 0) or (a < 0 and b < 0):
            same += 1
    if n < 4:
        return None
    return round(same / n, 2)


def _pearson(xs: list[float | None], ys: list[float | None]) -> float | None:
    paired = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if len(paired) < 5:
        return None
    x_vals = [p[0] for p in paired]
    y_vals = [p[1] for p in paired]
    if statistics.pstdev(x_vals) == 0 or statistics.pstdev(y_vals) == 0:
        return None
    return round(statistics.correlation(x_vals, y_vals), 3)


def harmonize() -> dict:
    rows = _load(CANONICAL / "prc_crime_ew.csv") + _load(CANONICAL / "prc_csa_ew.csv") + _load(
        CANONICAL / "ltim_uk_ye_march.csv"
    )
    extras = [
        "oms_prison_ew.csv",
        "dfe_cin_ew.csv",
        "csew_sexual_ew.csv",
        "ho_visas_uk_ye_march.csv",
        "ho_illegal_entry_uk_ye_march.csv",
        "ho_returns_detention_uk_ye_march.csv",
        "ho_asylum_support_ye_march.csv",
        "ho_resource_del_ye_march.csv",
        "uc_immigration_gb_ye_march.csv",
        "dwp_benefit_expenditure_ye_march.csv",
        "hmrc_paye_uk_ye_march.csv",
        "ons_awe_ye_march.csv",
        "dfe_pupils_england_ye_march.csv",
        "dfe_ks4_england_ye_march.csv",
        "dfe_capacity_england_ye_march.csv",
        "cls_england_ye_march.csv",
        "mhclg_homelessness_england_ye_march.csv",
        "mhclg_core_lettings_england_ye_march.csv",
        "mhclg_waiting_list_england_ye_march.csv",
        "ons_pipr_england_ye_march.csv",
        "tnl_grants_uk_ye_march.csv",
        "ho_safe_legal_uk_ye_march.csv",
        "ho_asylum_claims_uk_ye_march.csv",
        "ho_settlement_uk_ye_march.csv",
        "ho_citizenship_uk_ye_march.csv",
        "uk_hpi_england_ye_march.csv",
        "ho_migrant_journey_uk_calendar.csv",
    ]
    for name in extras:
        path = CANONICAL / name
        if path.exists():
            rows += _load(path)
    by_series: dict[str, dict[str, float]] = defaultdict(dict)
    meta = {}
    for row in rows:
        series = row["series_id"]
        year = row["ye_march"]
        by_series[series][year] = float(row["value"])
        meta[series] = {
            "geo_name": row["geo_name"],
            "geo_code": row["geo_code"],
            "unit": row["unit"],
            "source_id": row["source_id"],
        }

    core_years = sorted(
        set(by_series[STARTER_LEFT]) & set(by_series[STARTER_RIGHT]),
        key=int,
    )
    money_ids = {
        "ho_asylum_supported",
        "ho_asylum_hotels",
        "ho_asylum_dispersal",
        "ho_asylum_subsistence",
        "ho_asra_spend",
        "ho_enforcement_spend",
        "ho_border_force_spend",
        "ho_resource_del",
        "uc_cta",
        "uc_not_cta",
        "uc_refugee",
        "uc_cta_share",
        "dwp_total_spend",
        "dwp_uc_spend",
        "dwp_pension_spend",
        "hmrc_paye_uk",
        "hmrc_paye_nonuk",
        "awe_real_regular",
        "ho_visas_work",
        "ho_visas_study",
        "ho_visas_family",
        "dfe_eal_share",
        "dfe_eal_headcount",
        "dfe_capacity_excess",
        "dfe_ks4_att8_eal",
        "cls_belonging",
        "cls_get_along",
        "cls_trust",
        "mhclg_ta_households",
        "mhclg_homeless_duty",
        "mhclg_waiting_households",
        "ons_pipr_rent",
        "core_lets_total",
        "core_lets_other",
        "core_lets_other_share",
        "tnl_grants_gbp",
        "tnl_refugee_gbp",
        "tnl_refugee_share",
        "ho_returns_total",
        "ho_returns_enforced",
        "ho_returns_fno",
        "ho_detention_stock",
        "ho_detention_entering",
        "ho_hum_out_of_country",
        "ho_hum_extensions",
        "ho_hum_ukraine_out",
        "ho_hum_bno_out",
        "uk_hpi_england",
        "ho_settlement_grants",
        "ho_citizenship_grants",
        "ho_asylum_claims",
        "ho_asylum_decisions",
        "ho_asylum_protection",
        "ho_asylum_backlog",
        "ho_mj_settlement",
        "ho_mj_journeys",
        "ho_mj_expired_share_5y",
    }
    extra_years = set()
    for series_id in money_ids:
        extra_years |= set(by_series.get(series_id, {}))
    core_start = int(core_years[0])
    extra_years = {year for year in extra_years if int(year) >= core_start}
    years = sorted(set(core_years) | extra_years, key=int)
    labels = {
        "prc_crime_excl_fraud": ("Police-recorded crime excluding fraud (England and Wales)", "Crime (excl. fraud)"),
        "prc_violence": ("Police-recorded violence against the person (England and Wales)", "Violence"),
        "prc_theft": ("Police-recorded theft offences (England and Wales)", "Theft"),
        "prc_sexual_all": ("Police-recorded sexual offences, all ages (England and Wales)", "Sexual offences"),
        "prc_rape_adult": ("Police-recorded rape of a person aged 16+ (England and Wales)", "Recorded rape, 16+"),
        "csew_rape": ("Crime Survey: rape in the last year, including attempts, ages 16–59 (England and Wales)", "Adult rape (survey)"),
        "prc_csa_contact": ("Police-recorded child sexual offences, in person (England and Wales)", "Child sexual offences"),
        "prc_csa_images": ("Police-recorded obscene publications (England and Wales)", "Image offences"),
        "prc_csa_identifiable": ("Police-recorded child sexual offences, in person plus image crimes (England and Wales)", "Child sexual offences (all)"),
        "ltim_net": ("Long-term net migration (United Kingdom)", "Net migration"),
        "ltim_immigration": ("Long-term immigration (United Kingdom)", "Immigration"),
        "ltim_emigration": ("Long-term emigration (United Kingdom)", "Emigration"),
        "oms_prison_total": ("People in prison, 31 March (England and Wales)", "People in prison"),
        "oms_prison_sexual_sentenced": ("People in prison for a sexual offence, 31 March (England and Wales)", "In prison for a sex crime"),
        "oms_prison_foreign": ("People in prison who are not British citizens, 31 March (England and Wales)", "Non-British prisoners"),
        "dfe_cin_sexual_abuse": ("Children assessed with sexual abuse as a factor (England)", "Social-care sexual abuse"),
        "dfe_cin_cse": ("Children assessed with child sexual exploitation as a factor (England)", "Social-care CSE"),
        "dfe_cpp_sexual": ("Children starting a child protection plan, initial category sexual abuse (England)", "Child protection (sexual)"),
        "csew_sexual_assault": ("Crime Survey: sexual assault in the last year, ages 16–59 (England and Wales)", "Adult sexual assault"),
        "ho_visas_non_visit": ("Entry-clearance visas granted, excluding visitors and transit (United Kingdom)", "Legal visa grants"),
        "ho_illegal_entry": ("Detected arrivals via illegal entry routes (United Kingdom)", "Detected illegal entry"),
        "ho_returns_enforced": ("Enforced returns from the UK (United Kingdom)", "Enforced returns"),
        "ho_returns_voluntary": ("Voluntary returns from the UK (United Kingdom)", "Voluntary returns"),
        "ho_returns_total": ("Returns from the UK, enforced plus voluntary (United Kingdom)", "Returns from the UK"),
        "ho_port_refusals": ("Refused entry at port and subsequently departed (United Kingdom)", "Port refusals"),
        "ho_detention_stock": ("People in immigration detention, 31 March (United Kingdom)", "In detention, 31 March"),
        "ho_detention_entering": ("People entering immigration detention in the year (United Kingdom)", "Entering detention"),
        "ho_returns_fno": ("Foreign national offender returns (United Kingdom)", "FNO returns"),
        "ho_hum_out_of_country": ("Safe and legal (humanitarian) routes, out of country (United Kingdom)", "Safe routes, people coming"),
        "ho_hum_ukraine_out": ("Ukraine scheme visas granted from outside the UK (United Kingdom)", "Ukraine visas, people coming"),
        "ho_hum_bno_out": ("BN(O) Hong Kong visas granted from outside the UK (United Kingdom)", "BN(O) visas, people coming"),
        "ho_hum_resettled": ("People resettled in the UK (United Kingdom)", "Resettled"),
        "ho_hum_reunion": ("Refugee family reunion visas granted (United Kingdom)", "Refugee family reunion"),
        "ho_hum_extensions": ("Humanitarian extensions of stay in the UK (United Kingdom)", "Humanitarian extensions"),
        "ho_hum_ukraine_ext": ("Ukraine scheme extensions of stay in the UK (United Kingdom)", "Ukraine extensions"),
        "ho_hum_bno_ext": ("BN(O) Hong Kong extensions of stay in the UK (United Kingdom)", "BN(O) extensions"),
        "ho_hum_upe": ("Ukraine Permission Extension grants in the UK (United Kingdom)", "Ukraine Permission Extension"),
        "ho_asylum_supported": ("People on Home Office asylum support, 31 March (United Kingdom)", "On asylum support"),
        "ho_asylum_hotels": ("People in Home Office contingency hotels, 31 March (United Kingdom)", "In asylum hotels"),
        "ho_asylum_housed": ("People in Home Office-provided asylum accommodation, 31 March (United Kingdom)", "HO-housed"),
        "ho_asylum_dispersal": ("People in Home Office dispersal accommodation, 31 March (United Kingdom)", "Dispersal housing"),
        "ho_asylum_subsistence": ("People on subsistence-only asylum support, 31 March (United Kingdom)", "Subsistence only"),
        "ho_asra_spend": ("Home Office Resource DEL: asylum support, resettlement and accommodation (£ million)", "ASRA spend"),
        "ho_asylum_protection_spend": ("Home Office Resource DEL: asylum and protection, predecessor line (£ million)", "Asylum & Protection spend"),
        "ho_enforcement_spend": ("Home Office Resource DEL: immigration enforcement (£ million)", "Enforcement spend"),
        "ho_border_force_spend": ("Home Office Resource DEL: Border Force (£ million)", "Border Force spend"),
        "ho_resource_del": ("Home Office total Resource DEL outturn (£ million)", "Home Office Resource DEL"),
        "uc_cta": ("People on Universal Credit, Common Travel Area status, February (Great Britain)", "UC: UK/Ireland/right of abode"),
        "uc_not_cta": ("People on Universal Credit with a recorded non-CTA immigration status, February (Great Britain)", "UC: other recorded status"),
        "uc_refugee": ("People on Universal Credit recorded as refugees, February (Great Britain)", "UC: refugee"),
        "uc_euss": ("People on Universal Credit, EU Settlement Scheme, February (Great Britain)", "UC: EU settled status"),
        "uc_ilr": ("People on Universal Credit with indefinite leave, February (Great Britain)", "UC: indefinite leave"),
        "uc_cta_share": ("Share of Universal Credit with Common Travel Area status, February (Great Britain)", "UC: CTA share"),
        "uc_not_cta_share": ("Share of Universal Credit with a recorded non-CTA status, February (Great Britain)", "UC: other-status share"),
        "dwp_total_spend": ("Total benefit expenditure, outturn (£ million, Great Britain)", "Total benefit spend"),
        "dwp_uc_spend": ("Universal Credit expenditure, outturn (£ million, Great Britain)", "Universal Credit spend"),
        "dwp_pension_spend": ("State Pension expenditure, outturn (£ million, Great Britain)", "State Pension spend"),
        "dwp_pip_spend": ("Personal Independence Payment expenditure, outturn (£ million, Great Britain)", "PIP spend"),
        "dwp_hb_spend": ("Housing Benefit expenditure excluding Universal Credit, outturn (£ million, Great Britain)", "Housing Benefit spend"),
        "ho_visas_work": ("Entry-clearance work visas granted (United Kingdom)", "Work visa grants"),
        "ho_visas_study": ("Entry-clearance study visas granted (United Kingdom)", "Study visa grants"),
        "ho_visas_family": ("Entry-clearance family visas granted (United Kingdom)", "Family visa grants"),
        "hmrc_paye_uk": ("Payrolled employments, UK nationality at NI registration, March (United Kingdom)", "UK-national payroll jobs"),
        "hmrc_paye_eu": ("Payrolled employments, EU nationality at NI registration, March (United Kingdom)", "EU-national payroll jobs"),
        "hmrc_paye_noneu": ("Payrolled employments, non-EU nationality at NI registration, March (United Kingdom)", "Non-EU-national payroll jobs"),
        "hmrc_paye_nonuk": ("Payrolled employments, non-UK nationality at NI registration, March (United Kingdom)", "Non-UK-national payroll jobs"),
        "hmrc_paye_nonuk_share": ("Share of payrolled employments with non-UK nationality at NI registration, March (United Kingdom)", "Non-UK share of payroll jobs"),
        "hmrc_median_uk": ("Median monthly pay, UK-national payroll jobs, March (United Kingdom)", "Median pay, UK nationals"),
        "hmrc_median_eu": ("Median monthly pay, EU-national payroll jobs, March (United Kingdom)", "Median pay, EU nationals"),
        "hmrc_median_noneu": ("Median monthly pay, non-EU-national payroll jobs, March (United Kingdom)", "Median pay, non-EU nationals"),
        "awe_real_regular": ("Average weekly earnings, real regular pay, March (Great Britain)", "Real regular weekly pay"),
        "awe_nominal_regular": ("Average weekly earnings, regular pay excluding arrears, March (Great Britain)", "Cash regular weekly pay"),
        "dfe_eal_share": ("Share of pupils whose first language is other than English, January census (England)", "EAL share"),
        "dfe_eal_headcount": ("Pupils whose first language is other than English, January census (England)", "EAL pupils"),
        "dfe_english_headcount": ("Pupils whose first language is English, January census (England)", "English-first-language pupils"),
        "dfe_pupils_total": ("Pupils in state-funded schools, January census (England)", "Pupils"),
        "dfe_capacity_excess": ("Pupils in places that exceed reported school capacity, 1 May (England)", "Pupils over capacity"),
        "dfe_capacity_excess_pct": ("Share of pupils in places that exceed reported school capacity, 1 May (England)", "Over-capacity share"),
        "dfe_capacity_unfilled_pct": ("Share of school places unfilled, 1 May (England)", "Unfilled places"),
        "dfe_capacity_on_roll": ("Pupils on roll in mainstream state-funded schools, 1 May (England)", "Pupils on roll"),
        "dfe_ks4_att8_eal": ("Average Attainment 8, pupils with English as an additional language (England)", "Attainment 8, EAL"),
        "dfe_ks4_att8_english": ("Average Attainment 8, pupils with English as a first language (England)", "Attainment 8, English"),
        "dfe_ks4_em95_eal": ("Share of EAL pupils achieving grade 5 or above in English and maths (England)", "EAL, 9–5 English and maths"),
        "dfe_ks4_em95_english": ("Share of English-first-language pupils achieving grade 5 or above in English and maths (England)", "English first language, 9–5 English and maths"),
        "cls_belonging": ("Feel they belong very or fairly strongly to their immediate neighbourhood (England, 16+)", "Belonging"),
        "cls_get_along": ("Agree people from different backgrounds get on well in their local area (England, 16+)", "Different backgrounds get on"),
        "cls_trust": ("Say many people in the neighbourhood can be trusted (England, 16+)", "Neighbourhood trust"),
        "mhclg_ta_households": ("Households in temporary accommodation, 31 March (England)", "Temporary accommodation"),
        "mhclg_homeless_duty": ("Households owed a prevention or relief duty in the year (England)", "Homelessness duties owed"),
        "core_lets_total": ("New social lettings (England)", "New social lettings"),
        "core_lets_uk": ("New social lettings, UK-national lead tenant (England)", "New lets, UK national"),
        "core_lets_eea": ("New social lettings, EEA-national lead tenant (England)", "New lets, EEA"),
        "core_lets_other": ("New social lettings, lead tenant from outside the UK and EEA (England)", "New lets, rest of world"),
        "core_lets_uk_share": ("Share of new social lettings with a UK-national lead tenant (England)", "UK-national share of new lets"),
        "core_lets_other_share": ("Share of new social lettings with a lead tenant from outside the UK and EEA (England)", "Rest-of-world share of new lets"),
        "mhclg_waiting_households": ("Households on local authority housing registers, 31 March (England)", "Housing waiting list"),
        "ons_pipr_rent": ("Average monthly private rent, March (England)", "Private rent"),
        "uk_hpi_england": ("Average house price, March (England)", "House price"),
        "ho_settlement_grants": ("Grants of settlement (indefinite leave), year ending March (United Kingdom)", "Settlement grants"),
        "ho_citizenship_grants": ("Grants of British citizenship, year ending March (United Kingdom)", "Citizenship grants"),
        "ho_asylum_claims": ("People claiming asylum, year ending March (United Kingdom)", "Asylum claims"),
        "ho_asylum_decisions": ("Initial asylum decisions, year ending March (United Kingdom)", "Asylum decisions"),
        "ho_asylum_protection": ("Initial decisions granting protection, year ending March (United Kingdom)", "Protection grants"),
        "ho_asylum_backlog": ("Asylum cases awaiting a decision, 31 March (United Kingdom)", "Asylum backlog"),
        "ho_mj_settlement": ("People granted settlement, calendar year, migrant journey (United Kingdom)", "MJ settlement grants"),
        "ho_mj_settlement_work": ("Settlement grants whose journey started on a work route, calendar year (United Kingdom)", "MJ settlement, started on work"),
        "ho_mj_settlement_family": ("Settlement grants whose journey started on a family route, calendar year (United Kingdom)", "MJ settlement, started on family"),
        "ho_mj_settlement_study": ("Settlement grants whose journey started on a study route, calendar year (United Kingdom)", "MJ settlement, started on study"),
        "ho_mj_settlement_asylum": ("Settlement grants whose journey started on an asylum route, calendar year (United Kingdom)", "MJ settlement, started on asylum"),
        "ho_mj_journeys": ("New migrant journeys started, calendar year (United Kingdom)", "New journeys"),
        "ho_mj_expired_share_5y": ("Share of the cohort from five years earlier whose leave had expired (United Kingdom)", "Expired after 5 years"),
        "ho_mj_ilr_share_5y": ("Share of the cohort from five years earlier with indefinite leave (United Kingdom)", "ILR after 5 years"),
        "ho_mj_valid_share_5y": ("Share of the cohort from five years earlier still on limited leave (United Kingdom)", "Limited leave after 5 years"),
        "tnl_grants_gbp": ("National Lottery Community Fund awards (United Kingdom)", "Community Fund grants"),
        "tnl_refugee_gbp": ("Community Fund awards whose title, description or recipient name names refugees, asylum or migrants (United Kingdom)", "Refugee-named Lottery grants"),
        "tnl_refugee_n": ("Count of Community Fund awards in the refugee-named filter (United Kingdom)", "Refugee-named Lottery awards"),
        "tnl_refugee_share": ("Share of Community Fund pounds in the refugee-named filter (United Kingdom)", "Refugee-named share of Lottery grants"),
    }
    series_out = []
    values_map: dict[str, list[float | None]] = {}
    for series_id, (label, short) in labels.items():
        values = [by_series.get(series_id, {}).get(year) for year in years]
        if all(v is None for v in values):
            continue
        values_map[series_id] = values
        series_out.append(
            {
                "id": series_id,
                "label": label,
                "short": short,
                **meta.get(series_id, {}),
                "values": values,
                "index_first_overlap_100": _index(values),
                "year_on_year_change": _yoy(values),
                "pct_change": _pct_change(values),
                "z_score": _zscores(values),
            }
        )

    payload = {
        "alignment": {
            "period": "year_ending_march",
            "overlap_years": years,
            "left": STARTER_LEFT,
            "right": STARTER_RIGHT,
            "breaks": [
                {
                    "year": "2021",
                    "series_id": "ltim_net",
                    "reason": "ONS long-term migration method changes around June 2021. Treat pre- and post-2021 as related but not one series.",
                },
                {
                    "year": "2014",
                    "series_id": "prc_crime_excl_fraud",
                    "reason": "Home Office Counting Rules and recording practice tightened from 2014. Later rises mix reporting, recording, and any change in incidence. This break applies to recorded crime, including sexual offences and the child-named subset.",
                },
                {
                    "year": "2020",
                    "series_id": "oms_prison_total",
                    "reason": "Prison population fell in 2020 as receptions dropped during COVID-19. That is an operational break, not a sudden change in offending.",
                },
                {
                    "year": "2021",
                    "series_id": "csew_sexual_assault",
                    "reason": "The Crime Survey face-to-face interview was paused. There is no full year-ending-March 2021 figure, and year-ending-March 2022 is a half-year that is not plotted.",
                },
                {
                    "year": "2021",
                    "series_id": "csew_rape",
                    "reason": "The same Crime Survey pause. Rape prevalence in 2021 and the half-year to March 2022 are not plotted.",
                },
                {
                    "year": "2023",
                    "series_id": "ho_asylum_hotels",
                    "reason": "Home Office tables label contingency hotels from 2023. Earlier years are not ‘zero hotels’; the accommodation type was not published that way.",
                },
                {
                    "year": "2014",
                    "series_id": "ho_asylum_subsistence",
                    "reason": "Subsistence-only is a cash allowance without a Home Office house. It is not missing housing, not Universal Credit, and not a free-utilities package. Weekly cash rates are a current GOV.UK policy figure, not this 31 March stock.",
                },
                {
                    "year": "2024",
                    "series_id": "ho_asra_spend",
                    "reason": "ASRA is a new Resource DEL line from 2023-24. Asylum & Protection in 2022-23 is a predecessor and is not stitched on. Immigration Enforcement and Border Force also split out from Borders & Enforcement that year.",
                },
                {
                    "year": "2023",
                    "series_id": "uc_cta",
                    "reason": "Universal Credit immigration-status tables start in April 2022. The first February in the file is 2023, lined up with year ending March 2023. Earlier years are not zero claimants.",
                },
                {
                    "year": "2014",
                    "series_id": "dwp_uc_spend",
                    "reason": "Universal Credit expenditure starts as a small rollout. Earlier years are not a missing migrant bill; the benefit barely existed.",
                },
                {
                    "year": "2021",
                    "series_id": "hmrc_paye_uk",
                    "reason": "PAYE employments fell in March 2021 during COVID-19. That is an operational hole, not a law of the labour market.",
                },
                {
                    "year": "2021",
                    "series_id": "ho_visas_study",
                    "reason": "Study visa grants fell in the year ending March 2021 during COVID-19. That is a travel hole, not a campus emptying as a social law.",
                },
                {
                    "year": "2024",
                    "series_id": "ho_visas_study",
                    "reason": "Rules on who could come with a student changed from 2024. This file does not split main applicants from dependants, so the fall is the whole study group, not a named dependant series.",
                },
                {
                    "year": "2018",
                    "series_id": "dfe_eal_share",
                    "reason": "Before 2017/18, language was collected for compulsory school age only. The comparable EAL series starts in January 2018. Independent schools are excluded throughout.",
                },
                {
                    "year": "2020",
                    "series_id": "dfe_capacity_excess",
                    "reason": "The 2019/20 school capacity survey was cancelled. That year is missing, not zero overcrowding.",
                },
                {
                    "year": "2020",
                    "series_id": "dfe_ks4_att8_eal",
                    "reason": "GCSE awards in 2020 and 2021 used centre-assessed or teacher-assessed grades. 2022 was transitional. Those years are not the same exam system as 2019 or 2023 onwards. Academic year 2025/26, lined up with 2026, is the provisional release.",
                },
                {
                    "year": "2023",
                    "series_id": "cls_belonging",
                    "reason": "Community Life 2022/23 is not on this timeseries. 2023/24 and 2024/25 also used a larger local-authority sample. 2025/26 is the Community and Engagement Survey, October 2025 to March 2026, on the Community Life questions. Treat the run as related years, not one survey.",
                },
                {
                    "year": "2019",
                    "series_id": "mhclg_ta_households",
                    "reason": "H-CLIC replaced the older P1E collection from April 2018. 31 March 2018 is the last P1E snapshot. Later March stocks are H-CLIC. The Homelessness Reduction Act also widened who is owed a duty. 30 June 2026 is in the latest England time series and is not used: the series is the 31 March stock.",
                },
                {
                    "year": "2021",
                    "series_id": "core_lets_total",
                    "reason": "New social lettings fell in 2020/21 during COVID-19. That is an operational hole in the flow of lets, not a sudden change in who was eligible.",
                },
                {
                    "year": "2013",
                    "series_id": "mhclg_waiting_households",
                    "reason": "The Localism Act 2011 let councils set qualification criteria for the housing register. Lists fell after 2012. That is a policy break, not evidence that housing pressure or immigration eased.",
                },
                {
                    "year": "2019",
                    "series_id": "mhclg_waiting_households",
                    "reason": "Up to 2017-18 the snapshot is 1 April, not 31 March. From 2018-19 it is 31 March. Treat the one-day offset as a clock note, not a missing year.",
                },
                {
                    "year": "2015",
                    "series_id": "ons_pipr_rent",
                    "reason": "The Price Index of Private Rents starts in January 2015. Earlier private-rent indices are a different method and are not stitched on at local authority level.",
                },
                {
                    "year": "2015",
                    "series_id": "uk_hpi_england",
                    "reason": "The UK House Price Index March snapshot is aligned here from 2015, next to the rent series. It is a sold-home average, not rents, not asking prices, and not who bought. Local-authority figures are smoothed.",
                },
                {
                    "year": "2021",
                    "series_id": "ho_settlement_grants",
                    "reason": "Year ending March 2021 is the first complete March year in this settlement extract. 2020 has only one quarter and is left off. Settlement is indefinite leave, not EU Settlement Scheme status, and not citizenship.",
                },
                {
                    "year": "2013",
                    "series_id": "ho_mj_settlement",
                    "reason": "Migrant journey is calendar year (January–December), not year ending March. 2025 sits next to YE March 2025 as a related year, not the same 12 months. These settlement counts will not match the year-ending-March settlement extract.",
                },
                {
                    "year": "2018",
                    "series_id": "ho_mj_expired_share_5y",
                    "reason": "The year is the end of the five-year window. 2018 is the status of journeys that began in 2013. Expired leave is not a counted departure, and valid leave is not a count of people still in the UK.",
                },
                {
                    "year": "2020",
                    "series_id": "ho_mj_journeys",
                    "reason": "New journeys fell in calendar 2020 during COVID-19. The five-year panel for 2025 is that cohort’s status, not this year’s arrivals feeding this year’s settlement.",
                },
                {
                    "year": "2021",
                    "series_id": "ho_hum_bno_out",
                    "reason": "The BN(O) Hong Kong route opened in January 2021. Earlier years are not zero Hong Kong residents; the visa did not exist.",
                },
                {
                    "year": "2022",
                    "series_id": "ho_hum_ukraine_out",
                    "reason": "Ukraine family and sponsorship schemes opened in March 2022. Year ending March 2022 is a few weeks of grants, not a full year. Year ending March 2023 is the first complete year.",
                },
                {
                    "year": "2021",
                    "series_id": "ho_hum_resettled",
                    "reason": "Resettlement was paused in the second and third quarters of 2020 because of COVID-19. Year ending March 2021 is that hole, not a closed scheme. Afghan programmes then dominate 2022.",
                },
                {
                    "year": "2026",
                    "series_id": "ho_hum_extensions",
                    "reason": "Ukraine Permission Extension started in 2025 for people already here on Ukraine schemes. The 2026 jump is further leave, not arrivals.",
                },
                {
                    "year": "2021",
                    "series_id": "ho_returns_fno",
                    "reason": "Foreign national offender returns fell in 2021 during COVID-19. That is an operational hole, not a sudden change in who was convicted.",
                },
            ],
        },
        "incongruence": [
            "Crime is England and Wales; migration is the United Kingdom.",
            "Both series are annual flows, which is why they can sit on one time axis. They are not the same population.",
            "Recorded offences are not prevalence. The headline crime total excludes fraud, which is collected separately. Sexual offences are all ages. Child sexual offences are the subset whose codes name a child. Image offences are not all child-abuse images. Contact codes still include non-recent reports.",
            "Net migration is immigration minus emigration, not 'the immigrant population'.",
            "Prison figures are a stock on 31 March, not an annual flow. MoJ's 31 March series in these files starts in 2016.",
            "Foreign-national prisoners are counted by nationality, not immigration status. Irish citizens and long-settled residents are in that total.",
            "Prisoners sentenced for sexual offences are mostly adult-victim cases as well as child-victim cases. They are not a count of police-recorded CSA.",
            "Children in need sexual-abuse counts are England only, year ending 31 March, and count children with that factor on a social-care assessment — not police-recorded offences.",
            "Child sexual exploitation is a separate assessment factor. It is not added to sexual abuse; the same child can have both.",
            "Child protection plans with initial category sexual abuse are a later stage than an assessment factor, England only, and a small count.",
            "CSEW sexual assault is a survey of adults aged 16–59, not children. It is prevalence, not police-recorded crime.",
            "Recorded rape is Home Office codes for rape of a person aged 16+. Child-named rape sits inside the CSA total, not this line. The Crime Survey rape line is adults 16–59, including attempts, whether or not they told the police. Recorded rape is not convictions. The survey is not a named offender, and not immigration status.",
            "Entry-clearance grants exclude visitor and transit visas. They are not long-term net migration and not a count of people living in the UK.",
            "Detected illegal entry is detections on or shortly after arrival. The Home Office does not publish an official stock of people here without permission.",
            "Returns from the UK are enforced plus voluntary departures of people who were inside the country. Port refusals are a different object — those people did not enter. A return is not the unauthorised-population stock.",
            "People in immigration detention at 31 March are a stock. People entering detention in the year are a flow. Neither is a return, and neither is the stock of people here without permission.",
            "People on asylum support are a 31 March stock. They are not a pound total, not council tenants, and not the unauthorised population. Claimants include people who arrived illegally and people who first entered on a visa. Most are in Home Office-provided housing (dispersal, hotels, initial or other). Subsistence-only is a cash allowance without that housing. The Home Office destitution instruction says provided housing usually includes gas, electricity and water. That is in-kind in the accommodation contract, not a utilities time series and not Universal Credit. The weekly cash allowance is a current GOV.UK policy rate, not a 31 March observation.",
            "ASRA is Home Office Resource DEL for asylum support, resettlement and accommodation. It is not NHS spend, not mainstream benefits, and not a share of all UK tax. Outturn is used; plans are not. Contractor housing costs, including utilities in provided accommodation, sit inside this line. They are not published as a gas or electricity series.",
            "Universal Credit tables count people in Great Britain, not pounds and not the UK. February is aligned to year ending March. Common Travel Area status is UK, Ireland, or right of abode. No recourse to public funds keeps many people without permission, and many recent migrants, off this caseload. Employment on Universal Credit is a January snapshot because DWP publishes it with a one-month lag.",
            "Benefit expenditure is DWP Table 1a outturn in pounds, Great Britain. It is not split by immigration status. Forecasts are left out. State Pension is contribution-based for most people and is the largest line. Universal Credit spend is the bill for that benefit, not a split by who claimed it. DWP stopped publishing working-age benefit claimants by nationality at NI number registration because that was not nationality at the point of claiming.",
            "There is no official NHS spend-by-immigration-status series in these files. The Immigration Health Surcharge is income on many visa applications, not an NHS cost line.",
            "PAYE employments are jobs on payroll, not people, and not the Labour Force Survey. Nationality is that reported at National Insurance registration; later naturalisation is not updated, so non-UK counts run high. This is not immigration status and not illegal working.",
            "Average weekly earnings are whole-economy regular pay in Great Britain, not pay by country of birth or visa type. Real terms are adjusted for CPIH.",
            "Work visa grants are entry-clearance permissions. They are not a count of people in work and not net migration.",
            "Study visa grants are entry-clearance permissions in the Home Office study group. They are not students on campus, not a stock of people living here, and this file does not split main applicants from dependants.",
            "Family visa grants are entry-clearance permissions in the Home Office family group. They are not a household count, not student dependants as a separate series, and not net migration.",
            "Safe and legal (humanitarian) out-of-country totals mix visa-grant dates (Ukraine, BN(O), refugee family reunion) with resettlement arrival dates. They are people offered a route from outside the UK, not the Hum_01 headline that adds in-country extensions. They are not asylum hotels, not illegal entry, and not a stock of people living here.",
            "Humanitarian extensions are in-country grants of further leave, mostly Ukraine Permission Extension in 2026. Those people were already here. Adding them to out-of-country grants as ‘arrivals’ is the wrong object.",
            "Settlement grants are Home Office grants of indefinite leave to remain in the year ending March. Main applicants, dependants, and the residual ‘All’ type. They are a flow of ILR, not EU Settlement Scheme status, not citizenship, not this year’s arrivals, and not a stock of people living here. Year ending March 2021 is the first complete year in this extract.",
            "Citizenship grants are grants of British citizenship — naturalisation and registration — in the year ending March. A flow of grants, not a stock of citizens, and not settlement.",
            "Asylum claims are people raising a claim in the year ending March, main applicants plus dependants. Initial decisions and protection grants are a different flow in the same year. The backlog is cases awaiting an initial decision or further review on 31 March — a stock, not that year’s claims, not hotel occupancy, and not people on support. None of these is the ASRA pound total.",
            "Migrant journey is calendar year, not year ending March. A journey is a chain of leave with no more than 12 months between grants, not a visa count and not net migration. Settlement in that file is people granted indefinite leave in the calendar year, by the route they first entered on — what happens after a visa, not this year’s arrivals. Figures will not match the year-ending-March settlement extract. Holding valid leave or ILR does not confirm the person is still in the UK. Expired leave means the last recorded grant ran out with no further leave within 12 months, not a counted departure. Visitors are excluded. Asylum in this file is claims that resulted in a grant of protection.",
            "Foreign national offender returns count people who are not British citizens and have a conviction — in the UK of any offence, or abroad of a serious offence. The total includes enforced, voluntary and port returns, so it is not a slice of returns from inside the UK on this page. Nationality is not immigration status. Irish citizens and long-settled residents can appear. This is not who offended in the community, not the 31 March prison stock of non-British citizens, and not the unauthorised population.",
            "English as an additional language is a first-language-at-home flag in the January school census, England. It is not English proficiency, not nationality, and not a good proxy for recent immigration. Independent schools are excluded. Language totals before 2017/18 covered compulsory school age only.",
            "Pupils in excess of reported school capacity are not a count of overcrowding and not a count of migrant pupils. Unfilled places are a larger leftover. 2019/20 is missing because the survey was cancelled.",
            "Key stage 4 Attainment 8 is an average point score at the end of GCSEs in state-funded schools, England. First language is not immigration status. Grade boundaries and COVID disruption mean 2020–2022 are not one exam system with 2019 or 2023 onwards. Academic year 2025/26 is provisional.",
            "Belonging, cohesion and trust are survey percentages for adults aged 16+ in England. Years through 2024/25 are the Community Life Survey. 2025/26 is the Community and Engagement Survey, October 2025 to March 2026, on the same Community Life questions. ‘People from different backgrounds get on well’ is not an immigration measure. 2022/23 is missing from the published timeseries. Local-authority boosts exist for recent years only.",
            "Households in temporary accommodation are a 31 March stock in England, under a statutory homelessness duty. They are not people, not Home Office asylum hotels, and not immigration status. The authority that owes the duty can place households out of area. H-CLIC from 2018 is not the same collection as P1E.",
            "Households owed a prevention or relief duty are a financial-year flow of assessments, England, from 2018/19. That is not the stock in temporary accommodation.",
            "New social lettings are a financial-year flow of tenancies in England, not the stock of social tenants. Nationality is the lead tenant, grouped UK / EEA / all other countries, with imputation for missing values. That is not immigration status, not people here illegally, and not the waiting-list stock. Specific country of nationality is collected from 2024/25 only.",
            "Households on a local authority housing register are a 31 March stock in England (1 April for years to 2018). They are not unique households still needing a home — councils review lists at different speeds, and a household can sit on more than one register. The figures exclude existing council tenants seeking a transfer, but include existing tenants of other social landlords who want to move. The Localism Act 2011 let councils set qualification criteria and cut the list. That is not immigration status, not new social lettings, and not temporary accommodation. Telford and Wrekin stopped operating a register from 31 March 2021.",
            "Average private rent is the ONS Price Index of Private Rents in March, England. It is a market price for the stock of tenancies, new and existing, not advertised-only listings. It is not who pays the rent, not visa status, and not people here illegally. Scotland and Northern Ireland use a different collection and are left off.",
            "Average house price is the UK House Price Index for England in March: homes that sold, not asking prices, not rents, not who bought, and not immigration status. Local-authority figures are a smoothed average. Scotland and Northern Ireland sit in the national index but the scatter here is England and Wales local authorities, next to the rent map.",
            "Census overcrowding is the bedroom standard on Census Day 2021: occupancy rating of −1 or less. Households, not people. Country of birth of household members is not visa status and not people here illegally. A mixed household has both UK-born and born-abroad members, including UK-born children.",
        ],
        "association": {
            "levels_pearson": _pearson(values_map[STARTER_LEFT], values_map[STARTER_RIGHT]),
            "first_difference_pearson": _pearson(
                _yoy(values_map[STARTER_LEFT]), _yoy(values_map[STARTER_RIGHT])
            ),
            "note": "These scores use year-to-year changes, not the long climb. Ranking the years stops one wild year dominating. Same-direction is the share of years both rose or both fell. None of these is a cause.",
            "pairs": [p for p in (_pair_payload(pair, values_map, years) for pair in PAIRS) if p],
        },
        "series": series_out,
        "patterns": [p for p in (_pattern_payload(spec, series_out, years) for spec in PATTERNS) if p],
        "system": {
            "row_ids": [
                "prc_crime_excl_fraud",
                "prc_violence",
                "prc_theft",
                "prc_sexual_all",
                "prc_rape_adult",
                "prc_csa_contact",
                "dfe_cin_sexual_abuse",
                "dfe_cin_cse",
                "dfe_cpp_sexual",
                "csew_sexual_assault",
                "csew_rape",
                "ltim_net",
                "ho_visas_non_visit",
                "ho_illegal_entry",
                "oms_prison_total",
                "oms_prison_sexual_sentenced",
                "oms_prison_foreign",
            ],
            "money_row_ids": [
                "ho_asra_spend",
                "ho_enforcement_spend",
                "ho_border_force_spend",
                "ho_resource_del",
                "ho_asylum_supported",
                "ho_asylum_hotels",
                "ho_asylum_dispersal",
                "ho_asylum_subsistence",
                "ho_asylum_claims",
                "ho_asylum_decisions",
                "ho_asylum_protection",
                "ho_asylum_backlog",
                "ho_returns_total",
                "ho_returns_enforced",
                "ho_returns_fno",
                "ho_detention_stock",
                "ho_illegal_entry",
                "ltim_net",
            ],
            "work_row_ids": [
                "hmrc_paye_uk",
                "hmrc_paye_eu",
                "hmrc_paye_noneu",
                "hmrc_paye_nonuk_share",
                "awe_real_regular",
                "hmrc_median_uk",
                "hmrc_median_noneu",
                "ho_visas_work",
                "ho_visas_study",
                "ho_visas_family",
                "ho_hum_out_of_country",
                "ho_hum_ukraine_out",
                "ho_hum_bno_out",
                "ho_hum_extensions",
                "ho_settlement_grants",
                "ho_citizenship_grants",
                "ho_mj_settlement",
                "ho_mj_journeys",
                "ho_mj_expired_share_5y",
                "ho_mj_ilr_share_5y",
                "ltim_net",
            ],
            "benefits_row_ids": [
                "uc_cta",
                "uc_not_cta",
                "uc_euss",
                "uc_refugee",
                "uc_cta_share",
                "dwp_total_spend",
                "dwp_pension_spend",
                "dwp_uc_spend",
                "dwp_pip_spend",
                "ltim_net",
            ],
            "schools_row_ids": [
                "dfe_eal_share",
                "dfe_eal_headcount",
                "dfe_pupils_total",
                "dfe_capacity_excess",
                "dfe_capacity_excess_pct",
                "dfe_capacity_unfilled_pct",
                "dfe_ks4_att8_eal",
                "dfe_ks4_att8_english",
                "ltim_net",
            ],
            "cohesion_row_ids": [
                "cls_belonging",
                "cls_get_along",
                "cls_trust",
                "ltim_net",
            ],
            "housing_row_ids": [
                "mhclg_ta_households",
                "mhclg_homeless_duty",
                "mhclg_waiting_households",
                "ons_pipr_rent",
                "uk_hpi_england",
                "core_lets_total",
                "core_lets_uk",
                "core_lets_eea",
                "core_lets_other",
                "core_lets_other_share",
                "ltim_net",
            ],
            "grants_row_ids": [
                "tnl_grants_gbp",
                "tnl_refugee_gbp",
                "tnl_refugee_share",
                "ltim_net",
            ],
        },
        "places": _places(years),
    }
    snapshot_path = CANONICAL / "uc_employment_snapshot.json"
    snapshots: dict = {}
    if snapshot_path.exists():
        snapshots["uc_employment"] = json.loads(snapshot_path.read_text(encoding="utf-8"))
    birth_path = CANONICAL / "census_overcrowd_birth_snapshot.json"
    if birth_path.exists():
        snapshots["overcrowd_birth"] = json.loads(birth_path.read_text(encoding="utf-8"))
    mj_path = CANONICAL / "ho_migrant_journey_snapshot.json"
    if mj_path.exists():
        snapshots["migrant_journey"] = json.loads(mj_path.read_text(encoding="utf-8"))
    package_path = CANONICAL / "ho_asylum_support_package.json"
    if package_path.exists():
        snapshots["asylum_support"] = json.loads(package_path.read_text(encoding="utf-8"))
    if snapshots:
        payload["snapshots"] = snapshots
    payload["question"] = _question(
        payload["association"], payload["places"], payload["patterns"], series_out, years,
        snapshots,
    )
    CANONICAL.mkdir(parents=True, exist_ok=True)
    dump_json(CANONICAL / "aligned.json", payload)
    dump_json(WEB_DATA / "aligned.json", payload)
    _write_wide_csv(years, series_out)
    return payload


def _norm_place(name: str) -> str:
    return re.sub(r"\s+", " ", name.replace("&", "and")).strip().lower()


def _pfa_resolver():
    lookup_rows = _load(CANONICAL / "lad_csp_pfa.csv")
    by_code = {row["lad_code"]: row for row in lookup_rows}
    by_name = {_norm_place(row["lad_name"]): row for row in lookup_rows}
    by_csp = {_norm_place(row["csp_name"]): row for row in lookup_rows}
    by_pfa = {row["pfa_key"]: row for row in lookup_rows}
    csp_to_force: dict[str, str] = {}
    geo_path = RAW / "recrime-geo-pfa.csv"
    if geo_path.exists():
        for row in _load(geo_path):
            csp_to_force[_norm_place(row["CSP Name"])] = norm_force(row["Force Name"])
    aliases = {
        "somerset west and taunton": "avon and somerset",
        "mendip": "avon and somerset",
        "south somerset": "avon and somerset",
    }

    def resolve(code: str, name: str) -> dict | None:
        if code in by_code:
            return by_code[code]
        key = _norm_place(name)
        if key in by_name:
            return by_name[key]
        if key in by_csp:
            return by_csp[key]
        force_key = csp_to_force.get(key) or aliases.get(key)
        if force_key is None:
            for geo_key, geo_force in csp_to_force.items():
                if geo_key.endswith("_" + key):
                    force_key = geo_force
                    break
        if force_key in by_pfa:
            return by_pfa[force_key]
        return None

    return resolve


def _places(years: list[str]) -> dict | None:
    lookup_path = CANONICAL / "lad_csp_pfa.csv"
    crime_path = CANONICAL / "prc_crime_pfa.csv"
    pfa_path = CANONICAL / "prc_csa_pfa.csv"
    children_path = CANONICAL / "mye_children_lad.csv"
    people_path = CANONICAL / "mye_people_lad.csv"
    census_path = CANONICAL / "census_birthplace_lad.csv"
    needed = [lookup_path, pfa_path, children_path, census_path]
    if not all(p.exists() for p in needed):
        return None
    resolve = _pfa_resolver()

    def roll(path: Path, series_id: str, year: str | None = None) -> tuple[dict[str, float], dict[str, dict]]:
        out: dict[str, float] = defaultdict(float)
        meta: dict[str, dict] = {}
        unmatched = 0
        for row in _load(path):
            if row["series_id"] != series_id:
                continue
            if year and row["ye_march"] != year:
                continue
            info = resolve(row["geo_code"], row["geo_name"])
            if not info:
                unmatched += 1
                continue
            key = info["pfa_key"]
            out[key] += float(row["value"])
            meta[key] = info
        if unmatched:
            print(f"unmatched {unmatched} {series_id} rows when rolling to police force")
        return out, meta

    def force_counts(path: Path, latest: str) -> tuple[dict[str, float], dict[str, str]]:
        counts: dict[str, float] = defaultdict(float)
        names: dict[str, str] = {}
        for row in _load(path):
            if row["ye_march"] != latest:
                continue
            key = norm_force(row["geo_name"])
            if key == "british transport police":
                continue
            counts[key] += float(row["value"])
            names[key] = row["geo_name"]
        return counts, names

    latest = years[-1]
    children, meta = roll(children_path, "mye_children_0_15", latest)
    people = {}
    if people_path.exists():
        people, people_meta = roll(people_path, "mye_people", latest)
        meta = {**people_meta, **meta}
    born, _ = roll(census_path, "census_born_outside_uk")
    residents, _ = roll(census_path, "census_usual_residents")
    csa, csa_names = force_counts(pfa_path, latest)
    crime, crime_names = force_counts(crime_path, latest) if crime_path.exists() else ({}, {})

    def layer_areas(counts: dict[str, float], names: dict[str, str], pop: dict[str, float], count_key: str, pop_key: str) -> list[dict]:
        areas = []
        for key, offences in counts.items():
            denom = pop.get(key)
            if not denom:
                continue
            info = meta.get(key) or {}
            res = residents.get(key)
            out_uk = born.get(key)
            areas.append(
                {
                    "pfa_name": info.get("pfa_name") or names[key],
                    "pfa_code": info.get("pfa_code") or "",
                    count_key: int(round(offences)),
                    pop_key: int(round(denom)),
                    "rate_per_10k": round(10000.0 * offences / denom, 1),
                    "pct_born_outside_uk_2021": round(100.0 * out_uk / res, 1) if res and out_uk is not None else None,
                }
            )
        areas.sort(key=lambda row: row["rate_per_10k"], reverse=True)
        return areas

    csa_areas = layer_areas(csa, csa_names, children, "offences", "population")
    crime_areas = layer_areas(crime, crime_names, people, "offences", "population") if people else []
    birthplace = "Census 2021 usual residents born outside the UK, rolled from local authorities to police force areas. A stock on one day, not that year’s arrivals."
    payload = {
        "year": latest,
        "birthplace": birthplace,
        "crime": {
            "label": "Recorded crime excluding fraud",
            "rate_label": "Crimes per 10,000 residents",
            "denominator": "ONS mid-year population, all ages, in the previous calendar year, rolled with the ONS LAD→CSP→PFA lookup. Mid-year 2024 is the denominator for year ending March 2025.",
            "note": "A high recording rate and a high share born abroad in the same force is not evidence that one produced the other.",
            "association": _place_association(
                crime_areas,
                "That is a pattern of places, not a statement about who offended. Recording practice, age mix, and urban/rural differences are not controlled.",
                what="recorded crime",
            ),
            "areas": crime_areas,
        },
        "csa": {
            "label": "In-person child sexual offences",
            "rate_label": "CSA per 10,000 children aged 0–15",
            "denominator": "ONS mid-year population aged 0–15 in the previous calendar year, rolled the same way.",
            "note": "A high recording rate and a high share born abroad in the same force is not evidence that one produced the other.",
            "association": _place_association(
                csa_areas,
                "That is a pattern of places, not a statement about who offended. Recording practice, age mix, and urban/rural differences are not controlled.",
                what="recorded child sexual offences",
            ),
            "areas": csa_areas,
        },
    }
    local = _local_areas(latest)
    if local:
        payload["local"] = local
    return payload


TINY_PLACES = {"london, city of", "city of london", "isles of scilly"}
LAD_EW = re.compile(r"^(?:E0[6-9]|W06)\d{6}$")
# Census 2021 lower-tier codes that were recoded or merged before April 2025.
LAD_RECODES_2021_TO_2025 = {
    "E08000016": "E08000038",  # Barnsley
    "E08000019": "E08000039",  # Sheffield
    "E07000026": "E06000063",  # Allerdale → Cumberland
    "E07000028": "E06000063",  # Carlisle
    "E07000029": "E06000063",  # Copeland
    "E07000027": "E06000064",  # Barrow-in-Furness → Westmorland and Furness
    "E07000030": "E06000064",  # Eden
    "E07000031": "E06000064",  # South Lakeland
    "E07000163": "E06000065",  # Craven → North Yorkshire
    "E07000164": "E06000065",  # Hambleton
    "E07000165": "E06000065",  # Harrogate
    "E07000166": "E06000065",  # Richmondshire
    "E07000167": "E06000065",  # Ryedale
    "E07000168": "E06000065",  # Scarborough
    "E07000169": "E06000065",  # Selby
    "E07000187": "E06000066",  # Mendip → Somerset
    "E07000188": "E06000066",  # Sedgemoor
    "E07000246": "E06000066",  # Somerset West and Taunton
    "E07000189": "E06000066",  # South Somerset
}


def _current_lad(code: str) -> str:
    return LAD_RECODES_2021_TO_2025.get(code, code)


def _area_name(row: dict) -> str:
    return row.get("name") or row.get("pfa_name") or ""


def _sum_geo(path: Path, series_id: str, year: str | None = None, recode: bool = True) -> tuple[dict[str, float], dict[str, str]]:
    out: dict[str, float] = defaultdict(float)
    names: dict[str, str] = {}
    if not path.exists():
        return out, names
    for row in _load(path):
        if row["series_id"] != series_id:
            continue
        if year and row["ye_march"] != year:
            continue
        code = _current_lad(row["geo_code"]) if recode else row["geo_code"]
        if not code:
            continue
        out[code] += float(row["value"])
        names[code] = row["geo_name"]
    return out, names


def _latest_geo_year(path: Path, series_id: str) -> str | None:
    if not path.exists():
        return None
    years = [int(row["ye_march"]) for row in _load(path) if row["series_id"] == series_id]
    return str(max(years)) if years else None


def _local_areas(pfa_year: str) -> dict | None:
    ctyua_path = CANONICAL / "lad_ctyua.csv"
    census_path = CANONICAL / "census_birthplace_lad.csv"
    people_path = CANONICAL / "mye_people_lad.csv"
    eal_path = CANONICAL / "dfe_pupils_lad_ye_march.csv"
    cap_path = CANONICAL / "dfe_capacity_lad_ye_march.csv"
    asylum_path = CANONICAL / "ho_asylum_support_lad.csv"
    csp_lookup_path = CANONICAL / "csp_lad_pfa.csv"
    crime_path = CANONICAL / "prc_crime_csp.csv"
    occ_path = CANONICAL / "census_occupancy_lad.csv"
    ta_path = CANONICAL / "mhclg_ta_lad.csv"
    if not census_path.exists():
        return None
    born, _ = _sum_geo(census_path, "census_born_outside_uk")
    residents, _ = _sum_geo(census_path, "census_usual_residents")
    people, people_names = _sum_geo(people_path, "mye_people", pfa_year)
    ctyua_rows = _load(ctyua_path) if ctyua_path.exists() else []
    lad_to_cty = {row["lad_code"]: row for row in ctyua_rows}

    def to_ctyua(lad_values: dict[str, float]) -> tuple[dict[str, float], dict[str, str], int]:
        rolled: dict[str, float] = defaultdict(float)
        names: dict[str, str] = {}
        unmatched = 0
        for code, value in lad_values.items():
            info = lad_to_cty.get(code)
            if not info:
                unmatched += 1
                continue
            key = info["ctyua_code"]
            rolled[key] += value
            names[key] = info["ctyua_name"]
        return rolled, names, unmatched

    born_utla, utla_names, miss_born = to_ctyua(born)
    res_utla, _, miss_res = to_ctyua(residents)
    if miss_born or miss_res:
        print(f"unmatched census LAs rolling to county/unitary: born {miss_born}, residents {miss_res}")

    def pct_abroad(code: str, born_map=born, res_map=residents) -> float | None:
        out_uk = born_map.get(code)
        res = res_map.get(code)
        if not res or out_uk is None:
            return None
        return round(100.0 * out_uk / res, 1)

    def scatter(
        areas: list[dict],
        year: str,
        grain: str,
        label: str,
        y_label: str,
        note: str,
        assoc_note: str,
        columns: list[dict],
        what: str = "this measure",
    ) -> dict:
        areas = [row for row in areas if row.get("y") is not None]
        areas.sort(key=lambda row: row["y"], reverse=True)
        return {
            "chart": "scatter",
            "year": year,
            "grain": grain,
            "label": label,
            "y_key": "y",
            "y_label": y_label,
            "x_label": "% born outside the UK, 2021",
            "note": note,
            "association": _place_association(
                areas, assoc_note, y_key="y", name_key="name", what=what
            ),
            "columns": columns,
            "areas": areas,
        }

    local: dict = {}
    eal_year = _latest_geo_year(eal_path, "dfe_eal_share")
    if eal_year:
        eal_share, eal_names = _sum_geo(eal_path, "dfe_eal_share", eal_year, recode=False)
        eal_n, _ = _sum_geo(eal_path, "dfe_eal_headcount", eal_year, recode=False)
        areas = []
        for code, share in eal_share.items():
            abroad = pct_abroad(code, born_utla, res_utla)
            areas.append(
                {
                    "name": eal_names.get(code) or utla_names.get(code) or code,
                    "code": code,
                    "y": share,
                    "n": int(round(eal_n.get(code) or 0)),
                    "pct_born_outside_uk_2021": abroad,
                }
            )
        local["eal"] = scatter(
            areas,
            eal_year,
            "Education authority, England",
            "Pupils with English as an additional language",
            "EAL share of pupils (%)",
            "Each point is a local education authority. Horizontal is Census 2021 share born outside the UK, rolled up to the same authority. English as an additional language is still a language flag, not immigrant children.",
            "English as an additional language is a language flag, not immigrant children. Two related stocks are not a count of harm.",
            [
                {"key": "name", "label": "Education authority"},
                {"key": "y", "label": "EAL %"},
                {"key": "n", "label": "EAL pupils"},
                {"key": "pct_born_outside_uk_2021", "label": "Born outside UK, 2021"},
            ],
            "pupils who speak English as an additional language",
        )
    cap_year = _latest_geo_year(cap_path, "dfe_capacity_excess_pct")
    if cap_year:
        excess_pct, cap_names = _sum_geo(cap_path, "dfe_capacity_excess_pct", cap_year, recode=False)
        excess_n, _ = _sum_geo(cap_path, "dfe_capacity_excess", cap_year, recode=False)
        areas = []
        for code, share in excess_pct.items():
            abroad = pct_abroad(code, born_utla, res_utla)
            areas.append(
                {
                    "name": cap_names.get(code) or utla_names.get(code) or code,
                    "code": code,
                    "y": share,
                    "n": int(round(excess_n.get(code) or 0)),
                    "pct_born_outside_uk_2021": abroad,
                }
            )
        local["capacity"] = scatter(
            areas,
            cap_year,
            "Education authority, England",
            "Pupils in places above reported school capacity",
            "Share of pupils over capacity (%)",
            "Each point is a local education authority. DfE says pupils over reported capacity is not overcrowding. A local leftover can still be real where the England line is small.",
            "That is a pattern of places, not a cause, and not a migrant-pupil count.",
            [
                {"key": "name", "label": "Education authority"},
                {"key": "y", "label": "Over capacity %"},
                {"key": "n", "label": "Pupils over capacity"},
                {"key": "pct_born_outside_uk_2021", "label": "Born outside UK, 2021"},
            ],
            "pupils in schools over capacity",
        )
    asylum_year = _latest_geo_year(asylum_path, "ho_asylum_supported")
    if asylum_year:
        supported, asy_names = _sum_geo(asylum_path, "ho_asylum_supported", asylum_year)
        areas = []
        for code, n in supported.items():
            denom = people.get(code)
            if not denom:
                continue
            abroad = pct_abroad(code)
            areas.append(
                {
                    "name": asy_names.get(code) or people_names.get(code) or code,
                    "code": code,
                    "y": round(10000.0 * n / denom, 1),
                    "n": int(round(n)),
                    "population": int(round(denom)),
                    "pct_born_outside_uk_2021": abroad,
                }
            )
        local["asylum"] = scatter(
            areas,
            asylum_year,
            "Local authority, England and Wales",
            "People on Home Office asylum support",
            "People supported per 10,000 residents",
            "Each point is a local authority of registered address at 31 March. This is Home Office support, not council housing, and not people here illegally as a stock.",
            "Dispersal is a different map from the Census birthplace stock.",
            [
                {"key": "name", "label": "Local authority"},
                {"key": "n", "label": "People supported"},
                {"key": "y", "label": "Per 10,000"},
                {"key": "pct_born_outside_uk_2021", "label": "Born outside UK, 2021"},
            ],
            "people on asylum support",
        )
    occ_year = _latest_geo_year(occ_path, "census_overcrowded_households")
    if occ_year:
        over_n, occ_names = _sum_geo(occ_path, "census_overcrowded_households", occ_year)
        over_hh, _ = _sum_geo(occ_path, "census_households", occ_year)
        areas = []
        for code, n in over_n.items():
            hh = over_hh.get(code)
            if not hh:
                continue
            areas.append(
                {
                    "name": occ_names.get(code) or people_names.get(code) or code,
                    "code": code,
                    "y": round(100.0 * n / hh, 1),
                    "n": int(round(n)),
                    "pct_born_outside_uk_2021": pct_abroad(code),
                }
            )
        local["overcrowd"] = scatter(
            areas,
            occ_year,
            "Local authority, England and Wales",
            "Households overcrowded on the bedroom standard",
            "Overcrowded households (%)",
            "Each point is a local authority on Census Day 2021. Horizontal is share of usual residents born outside the UK. Vertical is the share of households with fewer bedrooms than the bedroom standard. Households versus people, two stocks on the same day, not a cause.",
            "That is two Census stocks, not who made whom overcrowded, and not immigration status.",
            [
                {"key": "name", "label": "Local authority"},
                {"key": "y", "label": "Overcrowded %"},
                {"key": "n", "label": "Overcrowded households"},
                {"key": "pct_born_outside_uk_2021", "label": "Born outside UK, 2021"},
            ],
            "overcrowded homes",
        )
    ta_year = _latest_geo_year(ta_path, "mhclg_ta_households")
    if ta_year:
        ta_n, ta_names = _sum_geo(ta_path, "mhclg_ta_households", ta_year)
        areas = []
        for code, n in ta_n.items():
            denom = people.get(code)
            if not denom:
                continue
            areas.append(
                {
                    "name": ta_names.get(code) or people_names.get(code) or code,
                    "code": code,
                    "y": round(10000.0 * n / denom, 1),
                    "n": int(round(n)),
                    "population": int(round(denom)),
                    "pct_born_outside_uk_2021": pct_abroad(code),
                }
            )
        local["ta"] = scatter(
            areas,
            ta_year,
            "Local authority, England",
            "Households in temporary accommodation",
            "Households in TA per 10,000 residents",
            "Each point is the local authority that owes the homelessness duty at 31 March. That authority can place households out of area. This is not Home Office asylum hotels, and not immigration status.",
            "That is a pattern of places, not who became homeless.",
            [
                {"key": "name", "label": "Local authority"},
                {"key": "n", "label": "Households in TA"},
                {"key": "y", "label": "Per 10,000"},
                {"key": "pct_born_outside_uk_2021", "label": "Born outside UK, 2021"},
            ],
            "households in temporary accommodation",
        )
    wait_path = CANONICAL / "mhclg_waiting_lad.csv"
    wait_year = _latest_geo_year(wait_path, "mhclg_waiting_households")
    if wait_year:
        wait_n, wait_names = _sum_geo(wait_path, "mhclg_waiting_households", wait_year)
        areas = []
        for code, n in wait_n.items():
            denom = people.get(code)
            if not denom:
                continue
            areas.append(
                {
                    "name": wait_names.get(code) or people_names.get(code) or code,
                    "code": code,
                    "y": round(10000.0 * n / denom, 1),
                    "n": int(round(n)),
                    "population": int(round(denom)),
                    "pct_born_outside_uk_2021": pct_abroad(code),
                }
            )
        local["wait"] = scatter(
            areas,
            wait_year,
            "Local authority, England",
            "Households on local authority housing registers",
            "Households on the register per 10,000 residents",
            "Each point is a local authority in England at 31 March. This is households on that council’s housing register, not unique households still needing a home, not new social lettings, and not immigration status. Telford and Wrekin stopped operating a register from 31 March 2021 and is left off.",
            "That is a pattern of places, not who joined the list, and not immigration status.",
            [
                {"key": "name", "label": "Local authority"},
                {"key": "n", "label": "Households on the register"},
                {"key": "y", "label": "Per 10,000"},
                {"key": "pct_born_outside_uk_2021", "label": "Born outside UK, 2021"},
            ],
            "households on housing waiting lists",
        )
    rent_path = CANONICAL / "ons_pipr_lad.csv"
    rent_year = _latest_geo_year(rent_path, "ons_pipr_rent")
    if rent_year:
        rent_n, rent_names = _sum_geo(rent_path, "ons_pipr_rent", rent_year)
        areas = []
        for code, n in rent_n.items():
            if not LAD_EW.match(code):
                continue
            areas.append(
                {
                    "name": rent_names.get(code) or people_names.get(code) or code,
                    "code": code,
                    "y": int(round(n)),
                    "pct_born_outside_uk_2021": pct_abroad(code),
                }
            )
        local["rent"] = scatter(
            areas,
            rent_year,
            "Local authority, England and Wales",
            "Average monthly private rent",
            "£ a month",
            "Each point is a local authority in England and Wales in March. Vertical is the ONS Price Index of Private Rents average monthly rent for the stock of tenancies. That is a market price, not who pays, not visa status, and not advertised-only listings. Scotland and Northern Ireland are left off.",
            "That is a pattern of places, not who paid the rent, and not immigration status. London sits under this.",
            [
                {"key": "name", "label": "Local authority"},
                {"key": "y", "label": "£ a month"},
                {"key": "pct_born_outside_uk_2021", "label": "Born outside UK, 2021"},
            ],
            "costly private rents",
        )
    hpi_path = CANONICAL / "uk_hpi_lad.csv"
    hpi_year = _latest_geo_year(hpi_path, "uk_hpi_england")
    if hpi_year:
        hpi_n, hpi_names = _sum_geo(hpi_path, "uk_hpi_england", hpi_year)
        areas = []
        for code, n in hpi_n.items():
            if not LAD_EW.match(code):
                continue
            areas.append(
                {
                    "name": hpi_names.get(code) or people_names.get(code) or code,
                    "code": code,
                    "y": int(round(n)),
                    "pct_born_outside_uk_2021": pct_abroad(code),
                }
            )
        local["hpi"] = scatter(
            areas,
            hpi_year,
            "Local authority, England and Wales",
            "Average house price",
            "£",
            "Each point is a local authority in England and Wales in March. Vertical is the UK House Price Index average price of homes that sold. That is a market price, not who bought, not private rents, and not immigration status. Local-authority figures are smoothed. Scotland and Northern Ireland are left off this scatter.",
            "That is a pattern of places, not who bought, and not immigration status. London sits under this.",
            [
                {"key": "name", "label": "Local authority"},
                {"key": "y", "label": "£"},
                {"key": "pct_born_outside_uk_2021", "label": "Born outside UK, 2021"},
            ],
            "costly house prices",
        )
    if csp_lookup_path.exists() and crime_path.exists():
        csp_rows = _load(csp_lookup_path)
        by_csp_code = {row["csp_code"]: row for row in csp_rows if row.get("csp_code")}
        by_csp_name = {_norm_place(row["csp_name"]): row for row in csp_rows}
        by_lad_name = {_norm_place(row["lad_name"]): row for row in csp_rows}
        csp_aliases = {
            "kings lynn and west norfolk": "king's lynn and west norfolk",
            "northern devon": "north devon",
        }
        crime_year = _latest_geo_year(crime_path, "prc_crime_excl_fraud") or pfa_year
        counts: dict[str, float] = defaultdict(float)
        names: dict[str, str] = {}
        unmatched = 0
        for row in _load(crime_path):
            if row["series_id"] != "prc_crime_excl_fraud" or row["ye_march"] != crime_year:
                continue
            raw_name = row["geo_name"]
            key = _norm_place(raw_name)
            if key.startswith("unassigned") or "airport" in key:
                continue
            key = csp_aliases.get(key, key)
            info = by_csp_code.get(row["geo_code"]) or by_csp_name.get(key) or by_lad_name.get(key)
            if not info:
                unmatched += 1
                continue
            key = info["lad_code"]
            counts[key] += float(row["value"])
            names[key] = info["lad_name"]
        if unmatched:
            print(f"unmatched {unmatched} CSP crime rows when rolling to local authority")
        areas = []
        for code, n in counts.items():
            denom = people.get(code)
            if not denom:
                continue
            areas.append(
                {
                    "name": names.get(code) or people_names.get(code) or code,
                    "code": code,
                    "y": round(10000.0 * n / denom, 1),
                    "n": int(round(n)),
                    "population": int(round(denom)),
                    "pct_born_outside_uk_2021": pct_abroad(code),
                }
            )
        local["crime"] = scatter(
            areas,
            crime_year,
            "Local authority, England and Wales",
            "Recorded crime excluding fraud",
            "Crimes per 10,000 residents",
            "Community safety partnership counts rolled to local authorities. A high recording rate and a high share born abroad in the same council is not evidence that one produced the other.",
            "That is a pattern of places, not a statement about who offended.",
            [
                {"key": "name", "label": "Local authority"},
                {"key": "n", "label": "Recorded"},
                {"key": "y", "label": "Per 10,000"},
                {"key": "pct_born_outside_uk_2021", "label": "Born outside UK, 2021"},
            ],
            "recorded crime",
        )
    tnl_path = CANONICAL / "tnl_refugee_lad.csv"
    tnl_year = _latest_geo_year(tnl_path, "tnl_refugee_gbp")
    if tnl_year:
        gbp, _ = _sum_geo(tnl_path, "tnl_refugee_gbp", tnl_year)
        n_grants: dict[str, int] = {}
        for row in _load(tnl_path):
            if row["series_id"] != "tnl_refugee_gbp" or row["ye_march"] != tnl_year:
                continue
            n_grants[row["geo_code"]] = int(float(row.get("n_grants") or 0))
        areas = []
        for code, denom in people.items():
            if not denom or not LAD_EW.match(code):
                continue
            value = gbp.get(code, 0.0)
            areas.append(
                {
                    "name": people_names.get(code) or code,
                    "code": code,
                    "y": round(value / denom, 2),
                    "n": n_grants.get(code, 0),
                    "pounds": int(round(value)),
                    "population": int(round(denom)),
                    "pct_born_outside_uk_2021": pct_abroad(code),
                }
            )
        local["grants"] = scatter(
            areas,
            tnl_year,
            "Local authority, England and Wales",
            "Community Fund awards naming refugees, asylum or migrants",
            "£ per resident",
            "Each point is a local authority in England and Wales. Vertical is pounds awarded in the year, per resident, for grants whose title, description or recipient name names refugees, asylum or migrants. Councils with none of those tagged awards sit at zero. Awards whose recipient has no local authority are left off this map, not treated as zero. That is our filter, not an official refugee-grant flag. Not people arriving, and not Home Office asylum support.",
            "That is a pattern of places, not who was funded to move, and not immigration status.",
            [
                {"key": "name", "label": "Local authority"},
                {"key": "n", "label": "Awards"},
                {"key": "pounds", "label": "Pounds"},
                {"key": "y", "label": "£ per resident"},
                {"key": "pct_born_outside_uk_2021", "label": "Born outside UK, 2021"},
            ],
            "refugee-named Lottery grants",
        )
    return local or None


def _place_plain(r: float | None, what: str) -> str:
    if r is None:
        return f"There are not enough places to compare {what} with how many people were born abroad."
    if r >= 0.7:
        return f"Places with more people born abroad clearly also have more {what}."
    if r >= 0.2:
        return f"Places with more people born abroad tend to have more {what}."
    if r <= -0.7:
        return f"Places with more people born abroad clearly have fewer {what}."
    if r <= -0.2:
        return f"Places with more people born abroad tend to have fewer {what}."
    return f"There is no clear place pattern between {what} and how many people were born abroad."


def _yoy_plain(r: float | None) -> str:
    if r is None:
        return "too few overlapping years to say whether the rises and falls match"
    if r >= 0.7:
        return "the rises and falls clearly go together"
    if r >= 0.2:
        return "the rises and falls tend to go together"
    if r <= -0.7:
        return "the rises and falls clearly go the other way"
    if r <= -0.2:
        return "the rises and falls often go the other way"
    return "the rises and falls do not lock"


def _place_association(
    areas: list[dict],
    note: str,
    y_key: str = "rate_per_10k",
    name_key: str = "pfa_name",
    what: str = "this measure",
) -> dict:
    usable = []
    for row in areas:
        name = _norm_place(row.get(name_key) or _area_name(row))
        if name in TINY_PLACES:
            continue
        if row.get("pct_born_outside_uk_2021") is None:
            continue
        if row.get(y_key) is None:
            continue
        usable.append(row)
    if len(usable) < 5:
        return {"n": len(usable), "note": note, "plain": _place_plain(None, what)}
    xs = [row["pct_born_outside_uk_2021"] for row in usable]
    ys = [row[y_key] for row in usable]
    by_rate = sorted(usable, key=lambda row: -row[y_key])
    by_abroad = sorted(usable, key=lambda row: -row["pct_born_outside_uk_2021"])
    top_rate = [_area_name(row) for row in by_rate[:10]]
    top_abroad = [_area_name(row) for row in by_abroad[:10]]
    pearson = _pearson(xs, ys)
    return {
        "n": len(usable),
        "pearson": pearson,
        "spearman": _spearman(xs, ys),
        "plain": _place_plain(pearson, what),
        "top10_rate": top_rate,
        "top10_born_abroad": top_abroad,
        "top10_overlap": sorted(set(top_rate) & set(top_abroad)),
        "highest_rate": {
            "name": _area_name(by_rate[0]),
            "rate_per_10k": by_rate[0].get("rate_per_10k", by_rate[0].get(y_key)),
            "y": by_rate[0][y_key],
            "pct_born_outside_uk_2021": by_rate[0]["pct_born_outside_uk_2021"],
        },
        "highest_abroad": {
            "name": _area_name(by_abroad[0]),
            "rate_per_10k": by_abroad[0].get("rate_per_10k", by_abroad[0].get(y_key)),
            "y": by_abroad[0][y_key],
            "pct_born_outside_uk_2021": by_abroad[0]["pct_born_outside_uk_2021"],
        },
        "note": note,
    }


def _place_degree(assoc: dict) -> tuple[str, str]:
    r = assoc.get("pearson")
    if r is None:
        return "These tables don't cover that", "warning"
    if r <= -0.2:
        return "We see the reverse", "success"
    if r >= 0.2:
        return "Places move together, not a cause", "info"
    return "No clear place pattern", "info"


def _qty(value, unit: str) -> str:
    if value is None:
        return "—"
    if unit.startswith("£"):
        rest = unit[1:].strip()
        n = f"{int(round(value)):,}" if isinstance(value, (int, float)) else value
        return f"£{n} {rest}".rstrip() if rest else f"£{n}"
    return f"{value} {unit}"


def _place_finding(
    assoc: dict,
    what: str,
    grain: str = "police force areas",
    unit: str = "per 10,000",
) -> str:
    if not assoc.get("n"):
        return f"Not enough {grain} to compare."
    overlap = assoc.get("top10_overlap") or []
    overlap_text = "none" if not overlap else ", ".join(overlap)
    hi_rate = assoc.get("highest_rate") or {}
    hi_ab = assoc.get("highest_abroad") or {}
    hi_y = hi_rate.get("y") if hi_rate.get("y") is not None else hi_rate.get("rate_per_10k")
    ab_y = hi_ab.get("y") if hi_ab.get("y") is not None else hi_ab.get("rate_per_10k")
    return (
        f"{_place_plain(assoc.get('pearson'), what)} "
        f"That is across {assoc.get('n', '—')} {grain}. "
        f"The ten highest places and the ten highest born-abroad places overlap in {overlap_text}. "
        f"{hi_rate.get('name', '—')} is highest "
        f"({_qty(hi_y, unit)}) and "
        f"{hi_rate.get('pct_born_outside_uk_2021', '—')}% born abroad. "
        f"{hi_ab.get('name', '—')} has the highest share born abroad "
        f"({hi_ab.get('pct_born_outside_uk_2021', '—')}%) and "
        f"{_qty(ab_y, unit)}."
    )


def _question(
    association: dict,
    places: dict | None,
    patterns: list[dict],
    series_out: list[dict],
    years: list[str],
    snapshots: dict | None = None,
) -> dict:
    pairs = {pair["id"]: pair for pair in association.get("pairs") or []}
    crime_mig = pairs.get("crime_vs_migration") or {}
    violence_mig = pairs.get("violence_vs_migration") or {}
    theft_mig = pairs.get("theft_vs_migration") or {}
    sexual_mig = pairs.get("sexual_vs_migration") or {}
    csew_mig = pairs.get("csew_vs_migration") or {}
    rape_mig = pairs.get("rape_vs_migration") or {}
    csew_rape_mig = pairs.get("csew_rape_vs_migration") or {}
    csa_mig = pairs.get("csa_vs_migration") or {}
    fno = pairs.get("migration_vs_fno") or {}
    asylum_mig = pairs.get("asylum_vs_migration") or {}
    asylum_det = pairs.get("asylum_vs_detections") or {}
    returns_det = pairs.get("returns_vs_detections") or {}
    returns_mig = pairs.get("returns_vs_migration") or {}
    detention_det = pairs.get("detention_vs_detections") or {}
    uk_jobs_mig = pairs.get("uk_jobs_vs_migration") or {}
    nonuk_jobs_mig = pairs.get("nonuk_jobs_vs_migration") or {}
    wages_mig = pairs.get("wages_vs_migration") or {}
    work_visa_mig = pairs.get("work_visas_vs_migration") or {}
    study_mig = pairs.get("study_vs_migration") or {}
    family_mig = pairs.get("family_vs_migration") or {}
    hum_out_mig = pairs.get("hum_out_vs_migration") or {}
    hum_ext_mig = pairs.get("hum_ext_vs_migration") or {}
    fno_det = pairs.get("fno_vs_detections") or {}
    fno_ret = pairs.get("fno_vs_returns") or {}
    fno_mig = pairs.get("fno_vs_migration") or {}
    uc_cta_mig = pairs.get("uc_cta_vs_migration") or {}
    uc_other_mig = pairs.get("uc_other_vs_migration") or {}
    dwp_bill_mig = pairs.get("dwp_bill_vs_migration") or {}
    uc_spend_mig = pairs.get("uc_spend_vs_migration") or {}
    eal_mig = pairs.get("eal_share_vs_migration") or {}
    excess_mig = pairs.get("excess_vs_migration") or {}
    belonging_mig = pairs.get("belonging_vs_migration") or {}
    get_along_mig = pairs.get("get_along_vs_migration") or {}
    trust_mig = pairs.get("trust_vs_migration") or {}
    ta_mig = pairs.get("ta_vs_migration") or {}
    duty_mig = pairs.get("duty_vs_migration") or {}
    lets_other_mig = pairs.get("lets_other_vs_migration") or {}
    lets_share_mig = pairs.get("lets_other_share_vs_migration") or {}
    wait_mig = pairs.get("wait_vs_migration") or {}
    rent_mig = pairs.get("rent_vs_migration") or {}
    hpi_mig = pairs.get("hpi_vs_migration") or {}
    settlement_mig = pairs.get("settlement_vs_migration") or {}
    citizenship_mig = pairs.get("citizenship_vs_migration") or {}
    mj_mig = pairs.get("mj_settlement_vs_migration") or {}
    claims_mig = pairs.get("asylum_claims_vs_migration") or {}
    claims_det = pairs.get("asylum_claims_vs_detections") or {}
    tnl_refugee_mig = pairs.get("tnl_refugee_vs_migration") or {}
    tnl_total_mig = pairs.get("tnl_total_vs_migration") or {}
    crime_place = ((places or {}).get("crime") or {}).get("association") or {}
    csa_place = ((places or {}).get("csa") or {}).get("association") or {}
    local = ((places or {}).get("local") or {})
    eal_place = (local.get("eal") or {}).get("association") or {}
    cap_place = (local.get("capacity") or {}).get("association") or {}
    asylum_place = (local.get("asylum") or {}).get("association") or {}
    crime_lad_place = (local.get("crime") or {}).get("association") or {}
    overcrowd_place = (local.get("overcrowd") or {}).get("association") or {}
    ta_place = (local.get("ta") or {}).get("association") or {}
    wait_place = (local.get("wait") or {}).get("association") or {}
    rent_place = (local.get("rent") or {}).get("association") or {}
    hpi_place = (local.get("hpi") or {}).get("association") or {}
    grant_place = (local.get("grants") or {}).get("association") or {}
    crime_degree, crime_tone = _place_degree(crime_place)
    csa_degree, csa_tone = _place_degree(csa_place)
    cap_lad_degree, cap_lad_tone = _place_degree(cap_place)
    asylum_lad_degree, asylum_lad_tone = _place_degree(asylum_place)
    crime_lad_degree, crime_lad_tone = _place_degree(crime_lad_place)
    overcrowd_lad_degree, overcrowd_lad_tone = _place_degree(overcrowd_place)
    ta_lad_degree, ta_lad_tone = _place_degree(ta_place)
    wait_lad_degree, wait_lad_tone = _place_degree(wait_place)
    rent_lad_degree, rent_lad_tone = _place_degree(rent_place)
    hpi_lad_degree, hpi_lad_tone = _place_degree(hpi_place)
    grant_lad_degree, grant_lad_tone = _place_degree(grant_place)
    eal_r = eal_place.get("pearson")
    if eal_r is None:
        eal_lad_degree, eal_lad_tone = "These tables don't cover that", "warning"
    elif eal_r >= 0.2:
        eal_lad_degree, eal_lad_tone = "These move together — language, not a harm count", "info"
    else:
        eal_lad_degree, eal_lad_tone = _place_degree(eal_place)
    by_pattern = {row["id"]: row for row in patterns}
    doors = {row["id"]: row for row in (by_pattern.get("doors") or {}).get("rows") or []}
    recording = {row["id"]: row for row in (by_pattern.get("recording") or {}).get("rows") or []}
    rape_pat = {row["id"]: row for row in (by_pattern.get("rape_stages") or {}).get("rows") or []}
    crime_mix = {row["id"]: row for row in (by_pattern.get("crime_mix") or {}).get("rows") or []}
    inflows = {row["id"]: row for row in (by_pattern.get("inflows") or {}).get("rows") or []}
    hotels_pat = {row["id"]: row for row in (by_pattern.get("asylum_hotels") or {}).get("rows") or []}
    support_pat = {row["id"]: row for row in (by_pattern.get("asylum_support") or {}).get("rows") or []}
    spend_pat = {row["id"]: row for row in (by_pattern.get("ho_spend") or {}).get("rows") or []}
    returns_pat = {row["id"]: row for row in (by_pattern.get("returns_flow") or {}).get("rows") or []}
    detention_pat = {row["id"]: row for row in (by_pattern.get("detention_stock") or {}).get("rows") or []}
    entering_pat = {row["id"]: row for row in (by_pattern.get("detention_entering") or {}).get("rows") or []}
    paye_pat = {row["id"]: row for row in (by_pattern.get("paye_jobs") or {}).get("rows") or []}
    wages_pat = {row["id"]: row for row in (by_pattern.get("wages") or {}).get("rows") or []}
    work_visas_pat = {row["id"]: row for row in (by_pattern.get("work_visas") or {}).get("rows") or []}
    routes_pat = {row["id"]: row for row in (by_pattern.get("legal_routes") or {}).get("rows") or []}
    hum_out_pat = {row["id"]: row for row in (by_pattern.get("hum_out") or {}).get("rows") or []}
    hum_ext_pat = {row["id"]: row for row in (by_pattern.get("hum_ext") or {}).get("rows") or []}
    fno_pat = {row["id"]: row for row in (by_pattern.get("fno_returns") or {}).get("rows") or []}
    uc_pat = {row["id"]: row for row in (by_pattern.get("uc_status") or {}).get("rows") or []}
    bill_pat = {row["id"]: row for row in (by_pattern.get("dwp_bill") or {}).get("rows") or []}
    eal_pat = {row["id"]: row for row in (by_pattern.get("eal_language") or {}).get("rows") or []}
    cap_pat = {row["id"]: row for row in (by_pattern.get("school_capacity") or {}).get("rows") or []}
    ks4_pat = {row["id"]: row for row in (by_pattern.get("ks4_language") or {}).get("rows") or []}
    belong_pat = {row["id"]: row for row in (by_pattern.get("cls_belonging") or {}).get("rows") or []}
    along_pat = {row["id"]: row for row in (by_pattern.get("cls_backgrounds") or {}).get("rows") or []}
    trust_pat = {row["id"]: row for row in (by_pattern.get("cls_trust") or {}).get("rows") or []}
    ta_pat = {row["id"]: row for row in (by_pattern.get("ta_stock") or {}).get("rows") or []}
    duty_pat = {row["id"]: row for row in (by_pattern.get("homeless_duty") or {}).get("rows") or []}
    wait_pat = {row["id"]: row for row in (by_pattern.get("waiting_list") or {}).get("rows") or []}
    rent_pat = {row["id"]: row for row in (by_pattern.get("private_rents") or {}).get("rows") or []}
    hpi_pat = {row["id"]: row for row in (by_pattern.get("house_prices") or {}).get("rows") or []}
    settlement_pat = {row["id"]: row for row in (by_pattern.get("settlement_grants") or {}).get("rows") or []}
    citizenship_pat = {row["id"]: row for row in (by_pattern.get("citizenship_grants") or {}).get("rows") or []}
    claims_pat = {row["id"]: row for row in (by_pattern.get("asylum_claims_flow") or {}).get("rows") or []}
    backlog_pat = {row["id"]: row for row in (by_pattern.get("asylum_backlog_stock") or {}).get("rows") or []}
    tnl_pat = {row["id"]: row for row in (by_pattern.get("tnl_grants") or {}).get("rows") or []}
    by_id = {row["id"]: row for row in series_out}

    def pct(row_id: str, group: dict) -> str:
        row = group.get(row_id) or {}
        change = row.get("change_pct")
        if change is None:
            return "—"
        sign = "+" if change > 0 else ""
        return f"{sign}{change}%"

    def latest(series_id: str) -> tuple[str, float] | None:
        src = by_id.get(series_id)
        if not src:
            return None
        return _last_present(src["values"], years)

    def at_year(series_id: str, year: str) -> float | None:
        src = by_id.get(series_id)
        if not src or year not in years:
            return None
        return src["values"][years.index(year)]

    def people(value: float | None) -> str:
        if value is None:
            return "—"
        return f"{int(round(value)):,}"

    def of_total(part, total) -> str:
        if not part or not total or not total[1]:
            return "—"
        return f"{round(100.0 * part[1] / total[1], 1)}%"

    def of_snap(row: dict, key: str) -> str:
        total = (row or {}).get("total")
        n = (row or {}).get(key)
        if not total or n is None:
            return "—"
        return f"{round(100.0 * n / total, 1)}%"

    def of_cohort(part: dict, whole: dict) -> str:
        p = (part or {}).get("total")
        w = (whole or {}).get("total")
        if not p or not w:
            return "—"
        return f"{round(100.0 * p / w, 1)}%"

    def pct_pts(row) -> str:
        if not row:
            return "—"
        return f"{row[1]:.1f}%"

    def billions(millions: float | None) -> str:
        if millions is None:
            return "—"
        return f"£{millions / 1000:.2f}bn"

    def money(pounds: float | None) -> str:
        if pounds is None:
            return "—"
        if abs(pounds) >= 1_000_000_000:
            return f"£{pounds / 1_000_000_000:.2f}bn"
        return f"£{pounds / 1_000_000:.1f}m"

    asra = latest("ho_asra_spend")
    asra_2024 = at_year("ho_asra_spend", "2024")
    del_latest = at_year("ho_resource_del", asra[0]) if asra else None
    asra_share = None
    if asra and del_latest:
        asra_share = round(100.0 * asra[1] / del_latest, 1)
    cta = latest("uc_cta")
    not_cta = latest("uc_not_cta")
    refugee = latest("uc_refugee")
    euss = latest("uc_euss")
    uc_den = None
    cta_share = None
    if cta and not_cta and cta[0] == not_cta[0]:
        uc_den = cta[1] + not_cta[1]
        cta_share = round(100.0 * cta[1] / uc_den, 1)
    dwp_total = latest("dwp_total_spend")
    dwp_uc = latest("dwp_uc_spend")
    dwp_pension = latest("dwp_pension_spend")
    dwp_pip = latest("dwp_pip_spend")
    dwp_hb = latest("dwp_hb_spend")
    dwp_2015 = at_year("dwp_total_spend", "2015")
    pension_share = None
    uc_spend_share = None
    if dwp_total and dwp_pension and dwp_total[0] == dwp_pension[0]:
        pension_share = round(100.0 * dwp_pension[1] / dwp_total[1], 1)
    if dwp_total and dwp_uc and dwp_total[0] == dwp_uc[0]:
        uc_spend_share = round(100.0 * dwp_uc[1] / dwp_total[1], 1)
    work_snap = ((snapshots or {}).get("uc_employment") or {})
    cta_work = work_snap.get("cta") or {}
    other_work = work_snap.get("not_cta") or {}
    refugee_work = work_snap.get("refugee") or {}
    supported = latest("ho_asylum_supported")
    hotels = latest("ho_asylum_hotels")
    dispersal = latest("ho_asylum_dispersal")
    subsistence = latest("ho_asylum_subsistence")
    housed = latest("ho_asylum_housed")
    asylum_pkg = ((snapshots or {}).get("asylum_support") or {})
    asylum_rates = asylum_pkg.get("rates") or {}
    asylum_claims = latest("ho_asylum_claims")
    asylum_decisions = latest("ho_asylum_decisions")
    asylum_protection = latest("ho_asylum_protection")
    asylum_backlog = latest("ho_asylum_backlog")
    settlement = latest("ho_settlement_grants")
    settlement_2021 = at_year("ho_settlement_grants", "2021")
    citizenship = latest("ho_citizenship_grants")
    citizenship_2013 = at_year("ho_citizenship_grants", "2013")
    mj_settled = latest("ho_mj_settlement")
    mj_work = latest("ho_mj_settlement_work")
    mj_family = latest("ho_mj_settlement_family")
    mj_study = latest("ho_mj_settlement_study")
    mj_asylum = latest("ho_mj_settlement_asylum")
    mj_journeys = latest("ho_mj_journeys")
    mj_expired_5y = latest("ho_mj_expired_share_5y")
    mj_ilr_5y = latest("ho_mj_ilr_share_5y")
    mj_valid_5y = latest("ho_mj_valid_share_5y")
    mj_snap = ((snapshots or {}).get("migrant_journey") or {})
    mj_end = mj_snap.get("end_year") or "2025"
    mj_cohorts = mj_snap.get("cohorts") or {}
    mj_2020 = (mj_cohorts.get("2020") or {}).get("all") or {}
    mj_2015 = (mj_cohorts.get("2015") or {}).get("all") or {}
    mj_2020_family = (mj_cohorts.get("2020") or {}).get("family") or {}
    mj_2020_study = (mj_cohorts.get("2020") or {}).get("study") or {}
    detections = latest("ho_illegal_entry")
    returns_total = latest("ho_returns_total")
    returns_enforced = latest("ho_returns_enforced")
    returns_voluntary = latest("ho_returns_voluntary")
    port_refusals = latest("ho_port_refusals")
    detention_stock = latest("ho_detention_stock")
    detention_entering = latest("ho_detention_entering")
    detention_2013 = at_year("ho_detention_stock", "2013")
    fno_returns = latest("ho_returns_fno")
    fno_2013 = at_year("ho_returns_fno", "2013")
    fno_2021 = at_year("ho_returns_fno", "2021")
    eal_share = latest("dfe_eal_share")
    eal_n = latest("dfe_eal_headcount")
    eal_2018 = at_year("dfe_eal_share", "2018")
    pupils = latest("dfe_pupils_total")
    excess = latest("dfe_capacity_excess")
    excess_pct = latest("dfe_capacity_excess_pct")
    unfilled = latest("dfe_capacity_unfilled_pct")
    excess_2013 = at_year("dfe_capacity_excess", "2013")
    att8_eal = latest("dfe_ks4_att8_eal")
    att8_eng = latest("dfe_ks4_att8_english")
    em95_eal = latest("dfe_ks4_em95_eal")
    em95_eng = latest("dfe_ks4_em95_english")
    belong = latest("cls_belonging")
    belong_2019 = at_year("cls_belonging", "2019")
    get_along = latest("cls_get_along")
    get_along_2019 = at_year("cls_get_along", "2019")
    trust = latest("cls_trust")
    trust_2019 = at_year("cls_trust", "2019")
    ta_hh = latest("mhclg_ta_households")
    ta_2013 = at_year("mhclg_ta_households", "2013")
    ta_2019 = at_year("mhclg_ta_households", "2019")
    duty_hh = latest("mhclg_homeless_duty")
    duty_2019 = at_year("mhclg_homeless_duty", "2019")
    lets_total = latest("core_lets_total")
    lets_uk = latest("core_lets_uk")
    lets_other = latest("core_lets_other")
    lets_uk_share = latest("core_lets_uk_share")
    lets_other_share = latest("core_lets_other_share")
    lets_other_share_2013 = at_year("core_lets_other_share", "2013")
    lets_other_share_2024 = at_year("core_lets_other_share", "2024")
    lets_other_2013 = at_year("core_lets_other", "2013")
    wait_hh = latest("mhclg_waiting_households")
    wait_2013 = at_year("mhclg_waiting_households", "2013")
    wait_2019 = at_year("mhclg_waiting_households", "2019")
    rent_hh = latest("ons_pipr_rent")
    rent_2015 = at_year("ons_pipr_rent", "2015")
    hpi_hh = latest("uk_hpi_england")
    hpi_2015 = at_year("uk_hpi_england", "2015")
    birth_snap = (snapshots or {}).get("overcrowd_birth") or {}
    birth_groups = {row["id"]: row for row in birth_snap.get("groups") or []}
    uk_crowd = birth_groups.get("uk") or {}
    out_crowd = birth_groups.get("outside") or {}
    mix_crowd = birth_groups.get("mixed") or {}
    eng_crowd_n = sum(row.get("overcrowded") or 0 for row in birth_groups.values())
    eng_crowd_hh = sum(row.get("households") or 0 for row in birth_groups.values())
    eng_crowd_share = round(100.0 * eng_crowd_n / eng_crowd_hh, 1) if eng_crowd_hh else None
    tnl_total = latest("tnl_grants_gbp")
    tnl_refugee = latest("tnl_refugee_gbp")
    tnl_refugee_count = latest("tnl_refugee_n")
    tnl_share = latest("tnl_refugee_share")
    tnl_total_2013 = at_year("tnl_grants_gbp", "2013")
    tnl_refugee_2013 = at_year("tnl_refugee_gbp", "2013")

    crime_chapter = {
        "answer": (
            "Not on crime — the first domain these series can answer. Recorded crime as a whole, "
            "sexual abuse inside that total, and child sexual abuse inside sexual offences, do not lock "
            "to net migration. That is not a clean bill of health for every other domain. "
            "Public money, work, benefits, schools, cohesion, housing, and Lottery grants are later open domains."
        ),
        "scope": (
            "This chapter is crime. Year ending March, 2013–2025 where the series exist. "
            "England and Wales for crime; United Kingdom for migration."
        ),
        "layers": [
            {"id": "overall", "label": "Crime overall", "href": "#crime-overall"},
            {"id": "sexual", "label": "Sexual abuse", "href": "#sexual-abuse"},
            {"id": "csa", "label": "Child sexual abuse", "href": "#child-sexual-abuse"},
        ],
        "glossary": [
            {
                "term": "Recorded crime",
                "text": "What police wrote down in England and Wales. Not a survey of how much crime happened. Fraud is left out of the headline total because it is collected separately.",
            },
            {
                "term": "Sexual offences",
                "text": "The sexual-crime slice of recorded crime, any age. Child sexual abuse is the part whose codes name a child.",
            },
            {
                "term": "CSA",
                "text": "Child sexual abuse. A subset of sexual offences — not a separate total beside them.",
            },
            {
                "term": "Net migration",
                "text": "People arriving to live in the UK, minus people leaving, for a year or more. Not how many people born abroad live here.",
            },
            {
                "term": "Born outside the UK",
                "text": "Share of usual residents on Census Day 2021. A stock, not that year’s migration, and not immigration status.",
            },
            {
                "term": "CSEW",
                "text": "Crime Survey for England and Wales. Here: share of adults aged 16–59 who say they were sexually assaulted, or raped, in the last year. Not children, not a police count, and not a conviction.",
            },
            {
                "term": "Recorded rape",
                "text": "Police writing-down of rape of a person aged 16+. A subset of sexual offences. Not the Crime Survey, not a guilty verdict, and not the offender’s immigration status. Child-named rape is inside CSA, not this line.",
            },
            {
                "term": "Rate",
                "text": "Recorded offences per 10,000 people living in that police force area. For CSA the denominator is children aged 0–15.",
            },
        ],
        "claims": [
            {
                "id": "national_crime",
                "group": "Crime overall",
                "nest": 0,
                "claim": "Net migration is driving recorded crime",
                "finding": (
                    f"Recorded crime and net migration: {_yoy_plain(crime_mig.get('yoy_r'))}. "
                    f"Violence: {_yoy_plain(violence_mig.get('yoy_r'))}. Theft: {_yoy_plain(theft_mig.get('yoy_r'))}. "
                    "Two long climbs can look related; the leftover wiggles do not lock."
                ),
                "degree": "The numbers don't back this",
                "tone": "success",
            },
            {
                "id": "places_crime",
                "group": "Crime overall",
                "nest": 0,
                "claim": "Communities with more people born abroad have more recorded crime",
                "finding": _place_finding(crime_place, "recorded crime"),
                "degree": crime_degree,
                "tone": crime_tone,
            },
            {
                "id": "places_crime_lad",
                "group": "Crime overall",
                "nest": 0,
                "claim": "Councils with more people born abroad have more recorded crime",
                "finding": _place_finding(
                    crime_lad_place,
                    "recorded crime",
                    grain="local authorities",
                    unit="per 10,000",
                ),
                "degree": crime_lad_degree,
                "tone": crime_lad_tone,
            },
            {
                "id": "recording_crime",
                "group": "Crime overall",
                "nest": 0,
                "claim": "The rise in recorded crime is a rise in crime, and immigration explains it",
                "finding": (
                    f"From 2013, recorded crime excluding fraud {pct('prc_crime_excl_fraud', crime_mix)}; "
                    f"violence {pct('prc_violence', crime_mix)}; theft {pct('prc_theft', crime_mix)}. "
                    "ONS already treats police-recorded crime as a poor guide to trends in incidence."
                ),
                "degree": "Looks like more recording, not a single crime wave",
                "tone": "info",
            },
            {
                "id": "prisons",
                "group": "Crime overall",
                "nest": 0,
                "claim": "More arrivals mean more non-British prisoners",
                "finding": (
                    f"Non-British prisoners and net migration: {_yoy_plain(fno.get('yoy_r'))}. "
                    "Nationality is not immigration status. Irish citizens and long-settled residents are in the foreign-national total."
                ),
                "degree": "The numbers don't back this",
                "tone": "success",
            },
            {
                "id": "detections",
                "group": "Crime overall",
                "nest": 0,
                "claim": "Detected illegal entry is the crime problem in communities",
                "finding": (
                    f"From 2019, detections {pct('ho_illegal_entry', inflows)}. "
                    "That is people found on or shortly after arrival, not a crime count. "
                    "Returns from the UK, and people in detention, are in Public money. "
                    "The Home Office does not publish an official stock of people here without permission."
                ),
                "degree": "That's not what this number counts",
                "tone": "warning",
            },
            {
                "id": "national_sexual",
                "group": "Sexual abuse, inside crime",
                "nest": 1,
                "claim": "Net migration is driving sexual abuse",
                "finding": (
                    f"Police-recorded sexual offences and net migration: {_yoy_plain(sexual_mig.get('yoy_r'))}. "
                    f"The adult survey of sexual assault: {_yoy_plain(csew_mig.get('yoy_r'))}."
                ),
                "degree": "The numbers don't back this",
                "tone": "success",
            },
            {
                "id": "recording_sexual",
                "group": "Sexual abuse, inside crime",
                "nest": 1,
                "claim": "The rise in recorded sexual crime is a rise in abuse, and immigration explains it",
                "finding": (
                    f"From 2013, recorded sexual offences {pct('prc_sexual_all', recording)}; "
                    f"Crime Survey adult sexual assault {pct('csew_sexual_assault', recording)}. "
                    "ONS already treats police-recorded sexual offences as a poor guide to incidence."
                ),
                "degree": "Looks like more recording, not more abuse",
                "tone": "info",
            },
            {
                "id": "national_rape",
                "group": "Sexual abuse, inside crime",
                "nest": 1,
                "claim": "Net migration is driving rape",
                "finding": (
                    f"Recorded rape of a person aged 16+ and net migration: {_yoy_plain(rape_mig.get('yoy_r'))}. "
                    f"The adult survey of rape: {_yoy_plain(csew_rape_mig.get('yoy_r'))}. "
                    "Neither series is convictions, and neither names who offended."
                ),
                "degree": "The numbers don't lock this to immigration",
                "tone": "success",
            },
            {
                "id": "recording_rape",
                "group": "Sexual abuse, inside crime",
                "nest": 1,
                "claim": "The rise in recorded rape is a rise in rape, and immigration explains it",
                "finding": (
                    f"From 2013, recorded rape {pct('prc_rape_adult', rape_pat)}; "
                    f"Crime Survey adult rape {pct('csew_rape', rape_pat)}. "
                    "A police file can climb while a random sample of adults does not. That points at reporting and recording, not a single immigration-driven wave. "
                    "This is still not a count of convicted rapists, and not a count by illegal status."
                ),
                "degree": "Looks like more recording, not a matching survey rise",
                "tone": "info",
            },
            {
                "id": "national_csa",
                "group": "Child sexual abuse, inside sexual abuse",
                "nest": 2,
                "claim": "Net migration is driving police-recorded child sexual offences",
                "finding": (
                    f"Police-recorded child sexual offences and net migration: {_yoy_plain(csa_mig.get('yoy_r'))}. "
                    "This is the child-named subset of sexual offences, not a separate epidemic beside them."
                ),
                "degree": "The numbers don't back this",
                "tone": "success",
            },
            {
                "id": "places_csa",
                "group": "Child sexual abuse, inside sexual abuse",
                "nest": 2,
                "claim": "Communities with more people born abroad have more recorded CSA",
                "finding": _place_finding(csa_place, "recorded child sexual offences"),
                "degree": csa_degree,
                "tone": csa_tone,
            },
            {
                "id": "recording_csa",
                "group": "Child sexual abuse, inside sexual abuse",
                "nest": 2,
                "claim": "The rise in recorded CSA is a rise in child abuse, and immigration explains it",
                "finding": (
                    f"From 2013, recorded in-person CSA {pct('prc_csa_contact', recording)}. "
                    f"From 2016, social-care CSE {pct('dfe_cin_cse', doors)}; "
                    f"sexual-category protection plans {pct('dfe_cpp_sexual', doors)}. "
                    "Social care did not climb with police recording."
                ),
                "degree": "Looks like more recording, not more abuse",
                "tone": "info",
            },
        ],
    }

    money_chapter = {
        "answer": (
            "Tax is spent on asylum support — a real Home Office bill, not a rumour. "
            "That support is a housing-and-cash package for destitute claimants, not Universal Credit. "
            "Gas, electricity and water in Home Office housing sit inside the accommodation contract, not a separate benefits line. "
            "Returns from the UK are a real outflow, not the stock of people here without permission. "
            "Foreign national offender returns are a nationality-and-conviction count, not who offended in the community. "
            "The detention estate at 31 March is a small stock next to the year’s flow of people entering detention. "
            "Asylum claims, initial decisions and the 31 March backlog are a different object from support and hotels; they do not by themselves change that bill. "
            "These tables do not give a total for ‘immigrants’ across housing, the NHS and benefits, "
            "and they do not give a spend figure for people here illegally. "
            "State benefits are a later domain. What public money can count is named below."
        ),
        "scope": (
            "This chapter is public money. Home Office outturn is financial years ending March. "
            "Asylum support is a 31 March stock of people on Section 95, 98 or 4. "
            "Most are in Home Office housing (dispersal or hotels); a small subsistence-only group gets cash without that housing. "
            "Weekly cash rates are a current GOV.UK policy figure, not this stock. "
            "Returns are a year-ending-March flow from inside the UK. "
            "Foreign national offender returns include port refusals as well as enforced and voluntary, so they are not a slice of that inside-UK total. "
            "Detention is a 31 March stock; people entering detention are a separate flow. "
            "State benefits — Universal Credit people and the DWP bill — are the next domain. "
            "None of these is NHS spend by immigration status."
        ),
        "layers": [
            {"id": "spend", "label": "Home Office spend", "href": "#public-money-spend"},
            {"id": "housing", "label": "Asylum housing", "href": "#asylum-housing"},
            {"id": "claims", "label": "Asylum claims", "href": "#asylum-claims"},
            {"id": "returns", "label": "Returns and detention", "href": "#returns-detention"},
            {"id": "fno", "label": "Foreign offenders", "href": "#returns-fno"},
            {"id": "benefits", "label": "Benefits", "href": "#benefits-caseload"},
            {"id": "nhs", "label": "NHS", "href": "#nhs-spend"},
        ],
        "glossary": [
            {
                "term": "ASRA",
                "text": "Asylum Support, Resettlement and Accommodation. A Home Office Resource DEL line: money the department spent, not all UK tax. It includes resettlement, not only hotels. Contractor housing costs, including utilities in provided accommodation, sit inside this line.",
            },
            {
                "term": "Asylum support",
                "text": "People the Home Office is housing or giving a cash allowance to at 31 March, under Section 95, 98 or 4, if they are destitute. A headcount, not a pound total. Not Universal Credit, not council housing. Provided housing usually includes gas, electricity and water as part of the contract. The weekly cash is a current GOV.UK rate, not this stock.",
            },
            {
                "term": "Dispersal accommodation",
                "text": "Home Office-contracted housing for people on asylum support. Not a council tenancy, and not a hotel. Utilities sit inside that contract, not a published gas or electricity series.",
            },
            {
                "term": "Subsistence only",
                "text": "A cash allowance without a Home Office house, for people who already have somewhere to stay. Not a free-utilities package, and not Universal Credit.",
            },
            {
                "term": "Cash allowance",
                "text": (
                    "The weekly payment on an ASPEN card for food, clothing and toiletries. "
                    + (
                        f"GOV.UK rate as at {asylum_rates.get('as_at')}: "
                        f"£{asylum_rates.get('self_catered_gbp_pw')} a person if self-catered, "
                        f"£{asylum_rates.get('meals_provided_gbp_pw')} if meals are provided. "
                        if asylum_rates.get("self_catered_gbp_pw") is not None
                        else ""
                    )
                    + "A policy rate, not a 31 March statistical series, and not a DWP benefit."
                ),
            },
            {
                "term": "Asylum claim",
                "text": "A person raising an asylum claim in the year ending March, main applicant or dependant. A flow of applications, not people in hotels, not the support bill, and not the 31 March backlog.",
            },
            {
                "term": "Initial decision",
                "text": "The Home Office’s first decision on an asylum claim in the year. Protection grants are the grant-of-protection slice. Not the backlog stock, and not a hotel count.",
            },
            {
                "term": "Asylum backlog",
                "text": "Cases awaiting an initial decision or further review on 31 March. A stock that day, not that year’s claims, not hotel occupancy, and not people on support.",
            },
            {
                "term": "Return from the UK",
                "text": "Enforced plus voluntary departures of people who were inside the UK. Not refused entry at port. Not the stock of people here without permission.",
            },
            {
                "term": "Enforced return",
                "text": "A Home Office removal of someone who was in the UK. The smaller slice of returns. Not a port refusal.",
            },
            {
                "term": "Voluntary return",
                "text": "A recorded departure of someone who was in the UK without an enforced removal. Still a return from inside the country, not a port refusal.",
            },
            {
                "term": "Port refusal",
                "text": "Refused entry at port and subsequently departed. Those people did not enter. They are not added into returns from the UK on this page.",
            },
            {
                "term": "Detention stock",
                "text": "People held in the detention estate or in prisons under immigration powers on 31 March. A stock that day, not the year’s flow of people entering detention, and not a return.",
            },
            {
                "term": "Foreign national offender return",
                "text": "A Home Office return of someone who is not a British citizen and has a conviction — in the UK of any offence, or abroad of a serious offence. Nationality, not immigration status. The total includes enforced, voluntary and port, so it is not a slice of returns from inside the UK on this page. Not who offended in the community, and not the 31 March prison stock of non-British citizens.",
            },
            {
                "term": "NRPF",
                "text": "No recourse to public funds. Many people on visas, and people here without permission, cannot claim Universal Credit or similar benefits. Destitute asylum seekers may get Home Office support instead — that is this chapter’s stock, not DWP.",
            },
            {
                "term": "Universal Credit status",
                "text": "Who is on the caseload, by immigration status recorded on DWP systems. People, not pounds. Great Britain. Common Travel Area means UK, Ireland, or right of abode.",
            },
            {
                "term": "IHS",
                "text": "Immigration Health Surcharge. A fee many visa applicants pay. It is income, not an official NHS spend-on-migrants line.",
            },
        ],
        "claims": [
            {
                "id": "asra_bill",
                "group": "Home Office spend",
                "nest": 0,
                "claim": "Tax is being spent on immigration, especially asylum hotels",
                "finding": (
                    f"ASRA outturn was {billions(asra_2024)} in year ending March 2024, "
                    f"then {billions(asra[1]) if asra else '—'} in {asra[0] if asra else '—'}"
                    f"{f', {asra_share}% of Home Office Resource DEL' if asra_share is not None else ''}. "
                    f"From 2024, ASRA {pct('ho_asra_spend', spend_pat)}. "
                    "That is Home Office asylum support, resettlement and accommodation — not hotels only, "
                    "not council housing, and not a share of all UK tax."
                ),
                "degree": "This spend is real, and it is not the whole tax bill",
                "tone": "info",
            },
            {
                "id": "enforcement_bill",
                "group": "Home Office spend",
                "nest": 0,
                "claim": "The only immigration cost is supporting arrivals; enforcement is small",
                "finding": (
                    f"From 2024, Immigration Enforcement {pct('ho_enforcement_spend', spend_pat)}; "
                    f"Border Force {pct('ho_border_force_spend', spend_pat)}; "
                    f"whole Home Office Resource DEL {pct('ho_resource_del', spend_pat)}. "
                    "These lines split out in 2023-24. They are still Home Office resource, not NHS or DWP."
                ),
                "degree": "Enforcement is a separate, smaller Home Office line",
                "tone": "info",
            },
            {
                "id": "asylum_hotels_claim",
                "group": "Asylum housing",
                "nest": 0,
                "claim": "Asylum hotels are filling up and that is the housing crisis",
                "finding": (
                    f"People in contingency hotels {pct('ho_asylum_hotels', hotels_pat)} from 2023. "
                    f"Latest, {hotels[0] if hotels else '—'}: {people(hotels[1]) if hotels else '—'} in hotels. "
                    f"People on any asylum support {pct('ho_asylum_supported', support_pat)} from 2014; "
                    f"latest {supported[0] if supported else '—'}: {people(supported[1]) if supported else '—'}. "
                    "This is Home Office support, not social housing lets, and not people here illegally as a stock."
                ),
                "degree": "Hotel use fell after the peak; support is still a large stock",
                "tone": "info",
            },
            {
                "id": "asylum_utilities",
                "group": "Asylum housing",
                "nest": 0,
                "claim": "Asylum seekers get free gas, electricity and water as a benefit",
                "finding": (
                    "Home Office-provided asylum housing usually includes gas, electricity and water. "
                    "That is the destitution instruction, not Universal Credit, not a DWP bill subsidy, "
                    "and not a utilities time series in these files. "
                    + (
                        f"On 31 March {supported[0]}, {people(supported[1])} people were on asylum support: "
                        f"{people(housed[1]) if housed else '—'} in Home Office housing"
                        f"{f' ({of_total(housed, supported)})' if housed and supported else ''}"
                        f" — {people(dispersal[1]) if dispersal else '—'} dispersal"
                        f"{f' ({of_total(dispersal, supported)})' if dispersal and supported else ''}, "
                        f"{people(hotels[1]) if hotels else '—'} hotels"
                        f"{f' ({of_total(hotels, supported)})' if hotels and supported else ''}; "
                        f"{people(subsistence[1]) if subsistence else '—'} subsistence-only"
                        f"{f' ({of_total(subsistence, supported)})' if subsistence and supported else ''}"
                        if supported
                        else "Most people on support are in Home Office housing"
                    )
                    + ". "
                    "Subsistence-only is cash without a Home Office house — not a free-utilities package. "
                    + (
                        f"The weekly cash is currently £{asylum_rates.get('self_catered_gbp_pw')} a person, "
                        f"or £{asylum_rates.get('meals_provided_gbp_pw')} if meals are provided "
                        f"({asylum_rates.get('as_at')} GOV.UK rate, not a March observation). "
                        if asylum_rates.get("self_catered_gbp_pw") is not None
                        else ""
                    )
                    + "Those housing costs sit inside ASRA, not Universal Credit."
                ),
                "degree": "In-kind in Home Office housing, not a DWP bill",
                "tone": "info",
            },
            {
                "id": "asylum_not_uc",
                "group": "Asylum housing",
                "nest": 0,
                "claim": "Asylum seekers are on Universal Credit like everyone else",
                "finding": (
                    "While a claim is outstanding they generally have no recourse to public funds. "
                    "Destitute claimants get Home Office support instead — housing and/or a cash allowance. "
                    "That stock is in this chapter. Universal Credit by immigration status is in Benefits. "
                    "The UC refugee line is people granted protection, not people waiting for a decision."
                ),
                "degree": "A different object from Universal Credit",
                "tone": "info",
            },
            {
                "id": "places_asylum",
                "group": "Asylum housing",
                "nest": 0,
                "claim": "Asylum support is dumped on communities that already have more people born abroad",
                "finding": _place_finding(
                    asylum_place,
                    "people on asylum support",
                    grain="local authorities in England and Wales",
                    unit="per 10,000",
                )
                + " This is dispersal of people the Home Office is supporting, not council housing.",
                "degree": asylum_lad_degree,
                "tone": asylum_lad_tone,
            },
            {
                "id": "asylum_vs_mig",
                "group": "Asylum housing",
                "nest": 0,
                "claim": "Net migration is what fills asylum support",
                "finding": (
                    f"People on asylum support and net migration: {_yoy_plain(asylum_mig.get('yoy_r'))}. "
                    f"Support and detected illegal entry: {_yoy_plain(asylum_det.get('yoy_r'))}. "
                    "Support includes visa-route claimants as well as small-boat arrivals."
                ),
                "degree": "Related objects, not the same bill",
                "tone": "info",
            },
            {
                "id": "asylum_claims_object",
                "group": "Asylum claims",
                "nest": 0,
                "claim": "Asylum claims are the same as hotels and the support bill",
                "finding": (
                    (
                        f"In {asylum_claims[0]}, {people(asylum_claims[1])} people claimed asylum"
                        if asylum_claims
                        else "Asylum claims are a flow of people raising a claim"
                    )
                    + (
                        f". Initial decisions that year: {people(asylum_decisions[1])}"
                        if asylum_decisions and asylum_claims and asylum_decisions[0] == asylum_claims[0]
                        else (
                            f". Latest initial decisions {asylum_decisions[0]}: {people(asylum_decisions[1])}"
                            if asylum_decisions
                            else ""
                        )
                    )
                    + (
                        f", of which {people(asylum_protection[1])} granted protection"
                        if asylum_protection and asylum_decisions and asylum_protection[0] == asylum_decisions[0]
                        else ""
                    )
                    + ". "
                    + f"From 2013, claims {pct('ho_asylum_claims', claims_pat)}; "
                    + f"initial decisions {pct('ho_asylum_decisions', claims_pat)}; "
                    + f"protection grants {pct('ho_asylum_protection', claims_pat)}. "
                    "That is applications and first decisions, not people in hotels, not the ASRA pound total, and not the 31 March backlog."
                ),
                "degree": "Related objects, not the same bill",
                "tone": "info",
            },
            {
                "id": "asylum_backlog_object",
                "group": "Asylum claims",
                "nest": 0,
                "claim": "The backlog is this year’s claims, and it is the hotel stock",
                "finding": (
                    (
                        f"On 31 March {asylum_backlog[0]}, {people(asylum_backlog[1])} cases were awaiting an initial decision or further review"
                        if asylum_backlog
                        else "The asylum backlog is a 31 March stock of cases waiting"
                    )
                    + ". "
                    + f"From 2013, that stock {pct('ho_asylum_backlog', backlog_pat)}. "
                    "A leftover of cases is not that year’s claims flow, not hotel occupancy, and not people on support."
                ),
                "degree": "A 31 March leftover, not hotels",
                "tone": "info",
            },
            {
                "id": "asylum_claims_lock",
                "group": "Asylum claims",
                "nest": 0,
                "claim": "Net migration is what fills asylum claims year to year",
                "finding": (
                    f"Asylum claims and net migration: {_yoy_plain(claims_mig.get('yoy_r'))}. "
                    f"Claims and detected illegal entry: {_yoy_plain(claims_det.get('yoy_r'))}. "
                    "Some people who claim asylum were detected on arrival; some first entered on a visa. Matching wiggles would still not mean the same people."
                ),
                "degree": (
                    "The rises and falls tend to go together — still not a cause"
                    if (claims_mig.get("yoy_r") or 0) >= 0.2
                    else "The numbers don't lock claims to net migration"
                ),
                "tone": "info" if (claims_mig.get("yoy_r") or 0) >= 0.2 else "success",
            },
            {
                "id": "not_removed",
                "group": "Returns and detention",
                "nest": 0,
                "claim": "They are not being removed",
                "finding": (
                    (
                        f"In {returns_total[0]}, {people(returns_total[1])} people were returned from the UK"
                        if returns_total
                        else "Returns from the UK are a real outflow"
                    )
                    + (
                        f" ({people(returns_enforced[1])} enforced, {people(returns_voluntary[1])} voluntary)"
                        if returns_enforced and returns_voluntary
                        else ""
                    )
                    + ". "
                    + (
                        f"Detected illegal entry that year: {people(detections[1])}."
                        if detections and returns_total and detections[0] == returns_total[0]
                        else (
                            f"Latest detections {detections[0]}: {people(detections[1])}."
                            if detections
                            else "Detections are a different flow."
                        )
                    )
                    + " "
                    + (
                        f"Port refusals that year: {people(port_refusals[1])} — people who never entered, not this returns total. "
                        if port_refusals and returns_total and port_refusals[0] == returns_total[0]
                        else ""
                    )
                    + f"From 2019, returns from the UK {pct('ho_returns_total', returns_pat)}; "
                    f"enforced returns {pct('ho_returns_enforced', returns_pat)}; "
                    f"detections {pct('ho_illegal_entry', returns_pat)}. "
                    "A return is not a detection. These are not the same people, and neither is the stock of people here without permission."
                ),
                "degree": "Returns are real, and they are not the illegal-population stock",
                "tone": "info",
            },
            {
                "id": "returns_lock",
                "group": "Returns and detention",
                "nest": 0,
                "claim": "Detections of illegal entry are what returns from the UK track year to year",
                "finding": (
                    f"Returns from the UK and detected illegal entry: {_yoy_plain(returns_det.get('yoy_r'))}. "
                    f"Returns and net migration: {_yoy_plain(returns_mig.get('yoy_r'))}. "
                    "Matching wiggles would still not mean the same people left. Port refusals stay out of this total."
                ),
                "degree": (
                    "The rises and falls tend to go together — still not a cause"
                    if (returns_det.get("yoy_r") or 0) >= 0.2
                    else "The numbers don't lock returns to detections"
                ),
                "tone": "info" if (returns_det.get("yoy_r") or 0) >= 0.2 else "success",
            },
            {
                "id": "fno_removed",
                "group": "Foreign offenders",
                "nest": 0,
                "claim": "Foreign criminals are not being removed",
                "finding": (
                    (
                        f"In {fno_returns[0]}, {people(fno_returns[1])} foreign national offenders were returned"
                        if fno_returns
                        else "Foreign national offender returns are a real outflow"
                    )
                    + (
                        f", compared with {people(fno_2013)} in 2013"
                        if fno_2013 is not None
                        else ""
                    )
                    + (
                        f" and {people(fno_2021)} in 2021"
                        if fno_2021 is not None
                        else ""
                    )
                    + ". "
                    + f"From 2013, FNO returns {pct('ho_returns_fno', fno_pat)}; "
                    f"returns from inside the UK {pct('ho_returns_total', fno_pat)}. "
                    "An FNO is not a British citizen and has a conviction. "
                    "That total includes port refusals as well as enforced and voluntary, so it is not a slice of returns from inside the UK. "
                    "Nationality is not immigration status, and this is not who offended in the community."
                ),
                "degree": "FNO returns are real, and they are not who offended",
                "tone": "info",
            },
            {
                "id": "fno_lock",
                "group": "Foreign offenders",
                "nest": 0,
                "claim": "Illegal arrivals are what foreign-offender returns track year to year",
                "finding": (
                    f"FNO returns and detected illegal entry: {_yoy_plain(fno_det.get('yoy_r'))}. "
                    f"FNO returns and returns from inside the UK: {_yoy_plain(fno_ret.get('yoy_r'))}. "
                    f"FNO returns and net migration: {_yoy_plain(fno_mig.get('yoy_r'))}. "
                    "Matching wiggles would still not mean the same people left, and FNO includes port."
                ),
                "degree": (
                    "The rises and falls tend to go together — still not a cause"
                    if (fno_det.get("yoy_r") or 0) >= 0.2
                    else "The numbers don't lock FNO returns to detections"
                ),
                "tone": "info" if (fno_det.get("yoy_r") or 0) >= 0.2 else "success",
            },
            {
                "id": "detention_stock_claim",
                "group": "Returns and detention",
                "nest": 0,
                "claim": "Everyone who arrives illegally is sitting in detention",
                "finding": (
                    (
                        f"On 31 March {detention_stock[0]}, {people(detention_stock[1])} people were in immigration detention"
                        if detention_stock
                        else "The detention estate at 31 March is a stock"
                    )
                    + (
                        f", compared with {people(detention_2013)} in 2013"
                        if detention_2013 is not None
                        else ""
                    )
                    + ". "
                    + (
                        f"People entering detention in {detention_entering[0]}: {people(detention_entering[1])}. "
                        if detention_entering
                        else ""
                    )
                    + f"From 2013, the 31 March stock {pct('ho_detention_stock', detention_pat)}; "
                    f"people entering detention {pct('ho_detention_entering', entering_pat)}. "
                    f"That stock and detections: {_yoy_plain(detention_det.get('yoy_r'))}. "
                    "A stock on one day is not the year’s flow, not a return, and not the unauthorised population."
                ),
                "degree": "The detention stock is small next to the year’s flow",
                "tone": "info",
            },
            {
                "id": "illegal_benefits",
                "group": "Benefits",
                "nest": 0,
                "claim": "Illegal immigrants are costing billions in benefits",
                "finding": (
                    "People here without permission generally have no recourse to public funds. "
                    "Destitute asylum seekers get a Home Office housing-and-cash package — that stock and the ASRA bill are in this chapter, not Universal Credit. "
                    "Universal Credit by immigration status, and the DWP benefits bill, are in the Benefits domain. "
                    "This chapter does not add them to Home Office asylum spend."
                ),
                "degree": "That's a different object — see Benefits",
                "tone": "info",
            },
            {
                "id": "legal_benefits",
                "group": "Benefits",
                "nest": 0,
                "claim": "Legal migrants are a drain on Universal Credit",
                "finding": (
                    "Universal Credit is people in Great Britain, not a pound total by status. "
                    "The Benefits domain names the caseload and the DWP bill separately."
                ),
                "degree": "See the Benefits domain",
                "tone": "info",
            },
            {
                "id": "nhs_migrants",
                "group": "NHS",
                "nest": 0,
                "claim": "Legal and illegal immigration is draining the NHS",
                "finding": (
                    "There is no official NHS spend-by-immigration-status series in these tables. "
                    "The Immigration Health Surcharge is a fee many visa applicants pay — income, not an NHS cost line. "
                    "Overseas visitor charging is a small recovery object, not migrant NHS use. "
                    "Asylum support spend is Home Office, not the NHS."
                ),
                "degree": "These tables don't cover that",
                "tone": "warning",
            },
            {
                "id": "illegal_total",
                "group": "NHS",
                "nest": 0,
                "claim": "We can add up the tax cost of people here illegally",
                "finding": (
                    "The Home Office does not publish an official stock of people here without permission. "
                    "Detections are arrivals found on or shortly after entry. Returns are an outflow from inside the UK. "
                    "Detention at 31 March is a small stock, not that group. Asylum support is a different object. "
                    "Without a stock, there is no official housing, NHS, or benefits total for people here illegally."
                ),
                "degree": "These tables don't cover that",
                "tone": "warning",
            },
        ],
    }

    uk_jobs = latest("hmrc_paye_uk")
    nonuk_jobs = latest("hmrc_paye_nonuk")
    eu_jobs = latest("hmrc_paye_eu")
    noneu_jobs = latest("hmrc_paye_noneu")
    nonuk_share = latest("hmrc_paye_nonuk_share")
    median_uk = latest("hmrc_median_uk")
    median_noneu = latest("hmrc_median_noneu")
    real_pay = latest("awe_real_regular")
    work_visas = latest("ho_visas_work")
    visas_2024 = at_year("ho_visas_work", "2024")
    study_visas = latest("ho_visas_study")
    study_2015 = at_year("ho_visas_study", "2015")
    study_2023 = at_year("ho_visas_study", "2023")
    family_visas = latest("ho_visas_family")
    family_2015 = at_year("ho_visas_family", "2015")
    family_2024 = at_year("ho_visas_family", "2024")
    hum_out = latest("ho_hum_out_of_country")
    ukraine_out = latest("ho_hum_ukraine_out")
    bno_out = latest("ho_hum_bno_out")
    reunion_visas = latest("ho_hum_reunion")
    resettled = latest("ho_hum_resettled")
    hum_ext = latest("ho_hum_extensions")
    upe = latest("ho_hum_upe")
    uk_2015 = at_year("hmrc_paye_uk", "2015")
    share_2015 = at_year("hmrc_paye_nonuk_share", "2015")
    hum_parts = []
    if hum_out:
        if ukraine_out and bno_out and ukraine_out[0] == hum_out[0] == bno_out[0]:
            hum_parts.append(
                f"{people(ukraine_out[1])} Ukraine visas, {people(bno_out[1])} BN(O) visas"
            )
        if resettled and reunion_visas and resettled[0] == reunion_visas[0] == hum_out[0]:
            hum_parts.append(
                f"{people(resettled[1])} resettled, {people(reunion_visas[1])} refugee family reunion"
            )
    hum_mix = f" ({', '.join(hum_parts)})" if hum_parts else ""

    work_chapter = {
        "answer": (
            "Not as a wipeout of UK jobs, and not as a simple cut in whole-economy real pay. "
            "Non-UK-national payroll jobs rose, and work visas spiked then fell. "
            "Study visa grants spiked then fell; family is the smaller work-study-family route. "
            "Safe and legal humanitarian offers from outside the UK peaked with Ukraine and Hong Kong, then fell; "
            "the 2026 humanitarian headline is mostly extensions for people already here. "
            "Settlement and citizenship grants are later permissions — indefinite leave, then British citizenship — not this year’s arrivals. "
            "The migrant-journey file is calendar year: who later got settlement, by the route they first entered on, and what share of a cohort still had leave five years on. "
            "These tables do not count illegal working, and they do not give a wage series by immigration status."
        ),
        "scope": (
            "This chapter is work and wages. PAYE jobs and median pay are March snapshots, United Kingdom. "
            "Average weekly earnings are Great Britain. Work, study and family visas are UK entry-clearance grants, year ending March. "
            "Safe and legal humanitarian routes split out-of-country grants and resettlement arrivals from in-country extensions. "
            "Settlement is grants of indefinite leave; citizenship is grants of British citizenship. Both are flows of permissions, not stocks of people living here. "
            "Migrant journey is calendar year, not year ending March. Settlement in that file is classified by first leave on the journey. "
            "Five-year outcomes are the status of the cohort that started five years earlier, observed at the end of the calendar year. Valid leave is not a count of people still in the UK. "
            "A grant is a permission, not a person living here. Nationality at National Insurance registration is not immigration status."
        ),
        "layers": [
            {"id": "jobs", "label": "Jobs", "href": "#work-jobs"},
            {"id": "wages", "label": "Wages", "href": "#work-wages"},
            {"id": "visas", "label": "Work visas", "href": "#work-visas"},
            {"id": "routes", "label": "Study and family", "href": "#work-routes"},
            {"id": "hum", "label": "Safe and legal", "href": "#work-hum"},
            {"id": "status", "label": "Settlement and citizenship", "href": "#work-status"},
            {"id": "journey", "label": "After a visa", "href": "#work-journey"},
            {"id": "illegal-work", "label": "Illegal working", "href": "#work-illegal"},
        ],
        "glossary": [
            {
                "term": "PAYE employment",
                "text": "A job on an employer’s payroll, from HMRC Real Time Information. One person can have more than one. Not a Labour Force Survey count of people.",
            },
            {
                "term": "Nationality at NI registration",
                "text": "What someone told HMRC when they got a National Insurance number. Later British citizenship is not updated, so the non-UK count runs high. Not visa status, and not ‘born abroad’.",
            },
            {
                "term": "AWE",
                "text": "Average weekly earnings. Whole-economy regular pay in Great Britain. Real terms take out inflation. Not a migrant wage series.",
            },
            {
                "term": "Work visa",
                "text": "An entry-clearance grant to work. A flow of permissions, not a count of people in jobs.",
            },
            {
                "term": "Study visa",
                "text": "An entry-clearance grant in the Home Office study group. Not students on campus, and this file does not split main applicants from dependants.",
            },
            {
                "term": "Family visa",
                "text": "An entry-clearance grant in the Home Office family group. Not a household count, and not student dependants as a separate series.",
            },
            {
                "term": "Safe and legal, people coming",
                "text": "Out-of-country humanitarian offers: Ukraine visa grants, BN(O) visa grants, refugee family reunion, and resettlement arrivals. Visa lines are grant dates; resettlement is arrival dates. Not in-country extensions, not asylum hotels, and not illegal entry.",
            },
            {
                "term": "Humanitarian extension",
                "text": "Further leave granted in the UK to people already here, on Ukraine schemes or the BN(O) route. Ukraine Permission Extension in 2025–26 is the large object. Not arrivals.",
            },
            {
                "term": "Settlement",
                "text": "A Home Office grant of indefinite leave to remain in the year ending March. Main applicants, dependants, and the residual ‘All’ type. Not EU Settlement Scheme status, not citizenship, not this year’s arrivals, and not a stock of people living here.",
            },
            {
                "term": "Citizenship grant",
                "text": "A grant of British citizenship — naturalisation or registration — in the year ending March. A flow of grants, not a stock of citizens, and not settlement.",
            },
            {
                "term": "Migrant journey",
                "text": "A chain of leave with no more than 12 months between grants, from the Home Office migrant-journey file. Calendar year, not year ending March. Not a visa count, not net migration, and not a count of people currently in the UK. Visitors are excluded.",
            },
            {
                "term": "Calendar year",
                "text": "January to December in the migrant-journey file. It sits next to the year ending 31 March as a related year, not the same 12 months. Figures will not match the year-ending-March settlement extract.",
            },
            {
                "term": "Expired leave",
                "text": "The last recorded grant on the journey ran out with no further leave within 12 months. Not a counted departure. Valid leave and ILR do not confirm the person is still in the UK.",
            },
        ],
        "claims": [
            {
                "id": "took_jobs",
                "group": "Jobs",
                "nest": 0,
                "claim": "Immigrants are taking British jobs",
                "finding": (
                    f"UK-national payroll jobs {pct('hmrc_paye_uk', paye_pat)} from 2015; "
                    f"latest {uk_jobs[0] if uk_jobs else '—'}: {people(uk_jobs[1]) if uk_jobs else '—'}"
                    f"{f' (from {people(uk_2015)} in 2015)' if uk_2015 else ''}. "
                    f"Non-UK-national payroll jobs {pct('hmrc_paye_nonuk', paye_pat)}; "
                    f"EU {pct('hmrc_paye_eu', paye_pat)}; non-EU {pct('hmrc_paye_noneu', paye_pat)}. "
                    f"Non-UK share {share_2015 if share_2015 is not None else '—'}% in 2015, "
                    f"{nonuk_share[1] if nonuk_share else '—'}% in {nonuk_share[0] if nonuk_share else '—'}. "
                    "These are jobs on payroll, nationality at NI registration, not people displaced."
                ),
                "degree": "UK payroll jobs did not collapse",
                "tone": "info",
            },
            {
                "id": "jobs_lock",
                "group": "Jobs",
                "nest": 0,
                "claim": "Net migration is what moves UK and non-UK jobs year to year",
                "finding": (
                    f"UK-national payroll jobs and net migration: {_yoy_plain(uk_jobs_mig.get('yoy_r'))}. "
                    f"Non-UK-national payroll jobs: {_yoy_plain(nonuk_jobs_mig.get('yoy_r'))}. "
                    "A matching wiggle is still not a cause."
                ),
                "degree": "UK payroll jobs move with the inflow more than non-UK jobs do — still not a cause",
                "tone": "info",
            },
            {
                "id": "wage_cut",
                "group": "Wages",
                "nest": 0,
                "claim": "Immigration is cutting wages",
                "finding": (
                    f"Whole-economy real regular weekly pay {pct('awe_real_regular', wages_pat)} from 2015; "
                    f"latest {real_pay[0] if real_pay else '—'}: £{real_pay[1] if real_pay else '—'} a week (Great Britain, CPIH). "
                    f"Median monthly payroll pay, UK nationals {pct('hmrc_median_uk', wages_pat)}; "
                    f"non-EU nationals {pct('hmrc_median_noneu', wages_pat)}. "
                    f"In {median_uk[0] if median_uk else '—'}, UK median £{people(median_uk[1]) if median_uk else '—'}; "
                    f"non-EU median £{people(median_noneu[1]) if median_noneu else '—'}. "
                    "AWE is not pay by immigration status. A median is not a typical new arrival."
                ),
                "degree": "No simple undercut in these pay series",
                "tone": "info",
            },
            {
                "id": "wage_lock",
                "group": "Wages",
                "nest": 0,
                "claim": "When net migration rises, real pay falls",
                "finding": (
                    f"Real regular weekly pay and net migration: {_yoy_plain(wages_mig.get('yoy_r'))}."
                ),
                "degree": "The wiggles often went opposite ways — not a cause",
                "tone": "info",
            },
            {
                "id": "visa_flood",
                "group": "Work visas",
                "nest": 0,
                "claim": "Work visas flooded the labour market and that is the jobs story",
                "finding": (
                    f"Work visa grants {pct('ho_visas_work', work_visas_pat)} from 2015"
                    f"{f'; they peaked at {people(visas_2024)} in 2024' if visas_2024 else ''}. "
                    f"Latest {work_visas[0] if work_visas else '—'}: {people(work_visas[1]) if work_visas else '—'}. "
                    f"Work visa grants and net migration: {_yoy_plain(work_visa_mig.get('yoy_r'))}. "
                    "A grant is a permission, not a job. PAYE non-EU employments are the stock on payroll."
                ),
                "degree": "Visas spiked, then fell; that is not the payroll stock",
                "tone": "info",
            },
            {
                "id": "study_flood",
                "group": "Study and family",
                "nest": 0,
                "claim": "Student visas are flooding the country",
                "finding": (
                    f"Study visa grants {pct('ho_visas_study', routes_pat)} from 2015"
                    f"{f', from {people(study_2015)}' if study_2015 is not None else ''}"
                    f"{f'; they peaked at {people(study_2023)} in 2023' if study_2023 is not None else ''}. "
                    f"Latest {study_visas[0] if study_visas else '—'}: {people(study_visas[1]) if study_visas else '—'}. "
                    f"Study visa grants and net migration: {_yoy_plain(study_mig.get('yoy_r'))}. "
                    "A grant is a permission, not a student on campus. This file does not split main applicants from dependants. "
                    "Rules on who could come with a student changed from 2024; that is one reason the study group moved."
                ),
                "degree": "Study grants spiked, then fell; that is not people living here",
                "tone": "info",
            },
            {
                "id": "family_flood",
                "group": "Study and family",
                "nest": 0,
                "claim": "Family reunion is the real inflow",
                "finding": (
                    f"Family visa grants {pct('ho_visas_family', routes_pat)} from 2015"
                    f"{f', from {people(family_2015)}' if family_2015 is not None else ''}"
                    f"{f'; they peaked at {people(family_2024)} in 2024' if family_2024 is not None else ''}. "
                    f"Latest {family_visas[0] if family_visas else '—'}: {people(family_visas[1]) if family_visas else '—'}. "
                    f"Family visa grants and net migration: {_yoy_plain(family_mig.get('yoy_r'))}. "
                    "This is the Home Office family group, not a household count, and not student dependants as a separate series. "
                    "It is the smaller of the three legal routes on this page."
                ),
                "degree": "Family is the smaller legal route, not the whole inflow",
                "tone": "info",
            },
            {
                "id": "hum_influx",
                "group": "Safe and legal",
                "nest": 0,
                "claim": "Ukraine and Hong Kong are the real influx — look at the 190,000 humanitarian total",
                "finding": (
                    (
                        f"In {hum_out[0]}, {people(hum_out[1])} people were offered a safe and legal route from outside the UK{hum_mix}"
                        if hum_out
                        else "Out-of-country humanitarian offers are a real flow"
                    )
                    + ". "
                    + (
                        f"In-country humanitarian extensions that year: {people(hum_ext[1])}"
                        if hum_ext and hum_out and hum_ext[0] == hum_out[0]
                        else ""
                    )
                    + (
                        f", of which {people(upe[1])} were Ukraine Permission Extension"
                        if upe and hum_ext and upe[0] == hum_ext[0]
                        else ""
                    )
                    + ". Those extensions are people already here. "
                    + f"From 2023, out-of-country offers {pct('ho_hum_out_of_country', hum_out_pat)}"
                    + (
                        f"; Ukraine visas {pct('ho_hum_ukraine_out', hum_out_pat)}; "
                        f"BN(O) visas {pct('ho_hum_bno_out', hum_out_pat)}"
                        if "ho_hum_ukraine_out" in hum_out_pat
                        else ""
                    )
                    + ". "
                    + f"Extensions {pct('ho_hum_extensions', hum_ext_pat)} from 2023. "
                    "Adding extensions into an arrivals total is the wrong object."
                ),
                "degree": "People coming fell after the peak; the 2026 jump is extensions",
                "tone": "info",
            },
            {
                "id": "hum_lock",
                "group": "Safe and legal",
                "nest": 0,
                "claim": "Net migration is what these humanitarian routes track year to year",
                "finding": (
                    f"Out-of-country safe routes and net migration: {_yoy_plain(hum_out_mig.get('yoy_r'))}. "
                    f"Humanitarian extensions and net migration: {_yoy_plain(hum_ext_mig.get('yoy_r'))}. "
                    "Extensions are people already here. Matching wiggles would still not mean the same people."
                ),
                "degree": (
                    "The rises and falls tend to go together — still not a cause"
                    if (hum_out_mig.get("yoy_r") or 0) >= 0.2
                    else "The numbers don't lock these routes to net migration"
                ),
                "tone": "info" if (hum_out_mig.get("yoy_r") or 0) >= 0.2 else "success",
            },
            {
                "id": "hum_not_asylum",
                "group": "Safe and legal",
                "nest": 0,
                "claim": "Safe and legal routes are the same as asylum hotels and small boats",
                "finding": (
                    "These grants and resettlement arrivals are Home Office humanitarian routes from outside the UK. "
                    "Asylum support and hotels are a 31 March stock in Public money. "
                    "Detected illegal entry is people found on or shortly after arrival. "
                    "They can sit on one clock. They are not the same people, and extensions are not arrivals."
                ),
                "degree": "Related objects, not the same inflow",
                "tone": "info",
            },
            {
                "id": "settlement_object",
                "group": "Settlement and citizenship",
                "nest": 0,
                "claim": "Settlement grants are this year’s arrivals taking jobs",
                "finding": (
                    (
                        f"In {settlement[0]}, {people(settlement[1])} people were granted settlement"
                        if settlement
                        else "Settlement grants are a flow of indefinite leave"
                    )
                    + (
                        f", from {people(settlement_2021)} in 2021"
                        if settlement_2021 is not None
                        else ""
                    )
                    + ". "
                    + f"From 2021, that flow {pct('ho_settlement_grants', settlement_pat)}. "
                    "That is indefinite leave to remain, not EU Settlement Scheme status, not citizenship, not this year’s arrivals, and not a count of people in jobs."
                ),
                "degree": "A later permission, not arrivals",
                "tone": "info",
            },
            {
                "id": "citizenship_object",
                "group": "Settlement and citizenship",
                "nest": 0,
                "claim": "Citizenship grants are a count of immigrants living here",
                "finding": (
                    (
                        f"In {citizenship[0]}, {people(citizenship[1])} people were granted British citizenship"
                        if citizenship
                        else "Citizenship grants are a flow of naturalisation and registration"
                    )
                    + (
                        f", from {people(citizenship_2013)} in 2013"
                        if citizenship_2013 is not None
                        else ""
                    )
                    + ". "
                    + f"From 2013, that flow {pct('ho_citizenship_grants', citizenship_pat)}. "
                    "A grant of citizenship is not a stock of citizens, not settlement, and not this year’s net migration."
                ),
                "degree": "A flow of grants, not a stock",
                "tone": "info",
            },
            {
                "id": "settlement_lock",
                "group": "Settlement and citizenship",
                "nest": 0,
                "claim": "Net migration is what fills settlement and citizenship grants year to year",
                "finding": (
                    f"Settlement grants and net migration: {_yoy_plain(settlement_mig.get('yoy_r'))}. "
                    f"Citizenship grants and net migration: {_yoy_plain(citizenship_mig.get('yoy_r'))}. "
                    "These are later permissions. Matching wiggles would still not mean the same people."
                ),
                "degree": (
                    "The rises and falls tend to go together — still not a cause"
                    if (settlement_mig.get("yoy_r") or 0) >= 0.2
                    else "The numbers don't lock these grants to net migration"
                ),
                "tone": "info" if (settlement_mig.get("yoy_r") or 0) >= 0.2 else "success",
            },
            {
                "id": "mj_not_arrivals",
                "group": "Migrant journey",
                "nest": 0,
                "claim": "Settlement in the migrant-journey file is this year’s arrivals",
                "finding": (
                    (
                        f"In calendar {mj_settled[0]}, {people(mj_settled[1])} people were granted settlement, by the route they first entered on"
                        if mj_settled
                        else "Migrant-journey settlement is a flow of indefinite leave, by first route"
                    )
                    + (
                        f" — {people(mj_work[1])} work, {people(mj_family[1])} family ({of_total(mj_family, mj_settled)}), "
                        f"{people(mj_study[1])} study ({of_total(mj_study, mj_settled)}), "
                        f"{people(mj_asylum[1])} asylum ({of_total(mj_asylum, mj_settled)})"
                        if mj_settled and mj_work and mj_family and mj_study and mj_asylum
                        else ""
                    )
                    + ". "
                    + (
                        f"New journeys that calendar year: {people(mj_journeys[1])}. "
                        if mj_journeys
                        else ""
                    )
                    + (
                        f"Family was {of_total(mj_family, mj_settled)} of {mj_settled[0]} settlement. "
                        f"Of the 2020 cohort — the people whose five-year status is observed at the end of {mj_end} — family was {of_cohort(mj_2020_family, mj_2020)} of journeys. "
                        if mj_settled and mj_family and mj_2020 and mj_2020_family
                        else ""
                    )
                    + "That is a later permission, classified by first leave, not this year’s visa grants, not jobs, and not the year-ending-March settlement extract."
                ),
                "degree": "A later permission, by first route — not arrivals",
                "tone": "info",
            },
            {
                "id": "mj_not_all_stay",
                "group": "Migrant journey",
                "nest": 0,
                "claim": "Once they get a visa they stay",
                "finding": (
                    (
                        f"Of journeys that started in 2020, observed at the end of {mj_expired_5y[0]}: "
                        f"{pct_pts(mj_expired_5y)} had expired leave, {pct_pts(mj_ilr_5y)} had indefinite leave, "
                        f"{pct_pts(mj_valid_5y)} still had limited leave"
                        if mj_expired_5y
                        else "Five years on, a large share of each cohort’s leave has expired"
                    )
                    + (
                        f". That cohort was {people(mj_2020.get('total'))} journeys — a COVID trough, not this year’s arrivals"
                        if mj_2020.get("total")
                        else ""
                    )
                    + (
                        f". Ten years on, of the 2015 cohort, {of_snap(mj_2015, 'expired')} had expired leave and {of_snap(mj_2015, 'ilr')} had ILR"
                        if mj_2015.get("total")
                        else ""
                    )
                    + ". "
                    "Expired means the last recorded grant ran out with no further leave within 12 months — not a counted departure. "
                    "Valid leave and ILR do not confirm the person is still in the UK."
                ),
                "degree": "The numbers don't back this",
                "tone": "success",
            },
            {
                "id": "mj_study_settlers",
                "group": "Migrant journey",
                "nest": 0,
                "claim": "Students become settlers",
                "finding": (
                    (
                        f"Study was {people(mj_2020_study.get('total'))} of {people(mj_2020.get('total'))} journeys in the 2020 cohort"
                        f" ({of_cohort(mj_2020_study, mj_2020)}). "
                        f"By the end of {mj_end}, {people(mj_2020_study.get('ilr'))} of those had ILR ({of_snap(mj_2020_study, 'ilr')})"
                        if mj_2020.get("total") and mj_2020_study.get("total") is not None
                        else "Study is a large first-leave slice of some cohorts"
                    )
                    + ". "
                    + (
                        f"Of people granted settlement in calendar {mj_settled[0]}, {of_total(mj_study, mj_settled)} had first entered on study. "
                        if mj_settled and mj_study
                        else ""
                    )
                    + (
                        f"Family in that same 2020 cohort: {of_snap(mj_2020_family, 'ilr')} had ILR by the end of {mj_end}. "
                        if mj_2020_family.get("total")
                        else ""
                    )
                    + "Study is a large first-leave slice; it is a small slice of settlement."
                ),
                "degree": "Study is a large first-leave slice, a small settlement slice",
                "tone": "success",
            },
            {
                "id": "mj_clock",
                "group": "Migrant journey",
                "nest": 0,
                "claim": "These settlement counts are the same as the year-ending-March settlement grants above",
                "finding": (
                    "Migrant journey is calendar year, January to December. "
                    "The settlement extract above is year ending March. They will not match. "
                    "2025 sits next to YE March 2025 as a related year, not the same 12 months."
                ),
                "degree": "Different clocks",
                "tone": "info",
            },
            {
                "id": "mj_lock",
                "group": "Migrant journey",
                "nest": 0,
                "claim": "Net migration is what fills migrant-journey settlement year to year",
                "finding": (
                    f"Migrant-journey settlement and net migration: {_yoy_plain(mj_mig.get('yoy_r'))}. "
                    "Calendar year versus year ending March. These are later permissions. Matching wiggles would still not mean the same people."
                ),
                "degree": (
                    "The rises and falls tend to go together — still not a cause"
                    if (mj_mig.get("yoy_r") or 0) >= 0.2
                    else "The numbers don't lock these grants to net migration"
                ),
                "tone": "info" if (mj_mig.get("yoy_r") or 0) >= 0.2 else "success",
            },
            {
                "id": "illegal_jobs",
                "group": "Illegal working",
                "nest": 0,
                "claim": "Illegal workers are taking jobs and undercutting wages",
                "finding": (
                    "PAYE is legal payroll. Nationality at NI registration is not ‘here illegally’. "
                    "Detected illegal entry is arrivals found on or shortly after entry, not people in work. "
                    "Returns and detention are in Public money — still not a count of people working without permission. "
                    "The Home Office does not publish an official stock of people working without permission, "
                    "and there is no official wage series for that group."
                ),
                "degree": "These tables don't cover that",
                "tone": "warning",
            },
        ],
    }

    benefits_chapter = {
        "answer": (
            "Not as a migrant takeover of Universal Credit, and not as an official ‘immigrants’ bill. "
            "Most people on Universal Credit are British, Irish, or have right of abode. "
            "Asylum seekers waiting for a decision are generally off this caseload; destitute claimants get a Home Office housing-and-cash package instead, counted in Public money. "
            "The DWP benefits bill is real, and most of it is State Pension. "
            "These tables do not split that bill by immigration status, and they do not count people here illegally on benefits."
        ),
        "scope": (
            "This chapter is state benefits. Universal Credit is people in Great Britain each February. "
            "Employment on UC is a January snapshot. DWP expenditure is financial-year outturn, pounds, not by status. "
            "No recourse to public funds keeps many people without permission, and many recent migrants, off this caseload. "
            "Asylum support is Home Office housing and/or a cash allowance, not a DWP benefit."
        ),
        "layers": [
            {"id": "caseload", "label": "Universal Credit", "href": "#benefits-caseload"},
            {"id": "work", "label": "In work", "href": "#benefits-work"},
            {"id": "bill", "label": "The bill", "href": "#benefits-spend"},
            {"id": "nrpf", "label": "Who is excluded", "href": "#benefits-nrpf"},
        ],
        "glossary": [
            {
                "term": "Universal Credit status",
                "text": "Who is on the caseload, by immigration status recorded on DWP systems. People, not pounds. Great Britain. Common Travel Area means UK, Ireland, or right of abode.",
            },
            {
                "term": "NRPF",
                "text": "No recourse to public funds. Many people on visas, and people here without permission, cannot claim Universal Credit or similar benefits. Destitute asylum seekers may get Home Office support instead — that is Public money, not this caseload.",
            },
            {
                "term": "Asylum support",
                "text": "Home Office housing and/or a weekly cash allowance for destitute asylum claimants. Not Universal Credit. Provided housing usually includes gas, electricity and water inside the contract. Subsistence-only is cash without that housing.",
            },
            {
                "term": "DWP outturn",
                "text": "What was spent, in pounds, in a financial year ending March. Not a forecast, and not a split by immigration status.",
            },
            {
                "term": "State Pension",
                "text": "Usually paid from National Insurance contributions. It is the largest line in the benefits bill. It is not Universal Credit, and it is not a count of recent arrivals.",
            },
        ],
        "claims": [
            {
                "id": "illegal_uc",
                "group": "Universal Credit",
                "nest": 0,
                "claim": "Illegal immigrants are costing billions in benefits",
                "finding": (
                    "People here without permission generally have no recourse to public funds. "
                    f"In {cta[0] if cta else 'February'}, {people(cta[1]) if cta else '—'} people on Universal Credit "
                    f"were UK, Irish, or right of abode"
                    f"{f' ({cta_share}% of those with a recorded status)' if cta_share is not None else ''}. "
                    f"{people(not_cta[1]) if not_cta else '—'} had another recorded status, including EU settled status "
                    f"and indefinite leave. Refugees: {people(refugee[1]) if refugee else '—'}. "
                    "This is a headcount in Great Britain, not pounds, and not people here illegally."
                ),
                "degree": "That's not what these numbers count",
                "tone": "warning",
            },
            {
                "id": "legal_uc",
                "group": "Universal Credit",
                "nest": 0,
                "claim": "Legal migrants are a drain on Universal Credit",
                "finding": (
                    f"From 2023, CTA caseload {pct('uc_cta', uc_pat)}; other recorded statuses {pct('uc_not_cta', uc_pat)}. "
                    f"EU Settlement Scheme: {people(euss[1]) if euss else '—'}. "
                    f"Non-CTA recorded statuses together: {people(not_cta[1]) if not_cta else '—'}. "
                    "Settled status and indefinite leave are people already allowed to live here, not this year’s arrivals. "
                    "There is no official UC spend series by immigration status in these files."
                ),
                "degree": "People on UC, not a migrant benefits bill",
                "tone": "info",
            },
            {
                "id": "uc_lock",
                "group": "Universal Credit",
                "nest": 0,
                "claim": "Net migration is what fills Universal Credit year to year",
                "finding": (
                    f"UK, Irish and CTA caseload and net migration: {_yoy_plain(uc_cta_mig.get('yoy_r'))}. "
                    f"Other recorded statuses: {_yoy_plain(uc_other_mig.get('yoy_r'))}. "
                    "The immigration-status tables only have a few Februaries, so a short series is not a hidden cause."
                ),
                "degree": "Too short a series to treat as a law",
                "tone": "info",
            },
            {
                "id": "uc_jobs",
                "group": "In work",
                "nest": 0,
                "claim": "Migrants on Universal Credit are not working",
                "finding": (
                    f"In {work_snap.get('period_label', 'January')}, "
                    f"{cta_work.get('in_work_share', '—')}% of CTA claimants were in PAYE or self-employment "
                    f"({people(cta_work.get('in_work'))} in work, {people(cta_work.get('out_of_work'))} not). "
                    f"Other recorded statuses: {other_work.get('in_work_share', '—')}% in work "
                    f"({people(other_work.get('in_work'))} in work, {people(other_work.get('out_of_work'))} not). "
                    f"Refugees: {refugee_work.get('in_work_share', '—')}% in work. "
                    "Universal Credit is designed to be claimed in work. This is not people here illegally."
                ),
                "degree": "A large share of non-CTA claimants are in work",
                "tone": "info",
            },
            {
                "id": "dwp_bill_claim",
                "group": "The bill",
                "nest": 0,
                "claim": "Immigration is blowing up the benefits bill",
                "finding": (
                    f"Total benefit expenditure {pct('dwp_total_spend', bill_pat)} from 2015; "
                    f"latest {dwp_total[0] if dwp_total else '—'}: {billions(dwp_total[1]) if dwp_total else '—'}"
                    f"{f' (from {billions(dwp_2015)} in 2015)' if dwp_2015 else ''}. "
                    f"State Pension {pct('dwp_pension_spend', bill_pat)}; "
                    f"{billions(dwp_pension[1]) if dwp_pension else '—'}"
                    f"{f', {pension_share}% of the total' if pension_share is not None else ''}. "
                    f"Universal Credit spend {billions(dwp_uc[1]) if dwp_uc else '—'}"
                    f"{f', {uc_spend_share}% of the total' if uc_spend_share is not None else ''}. "
                    f"The benefits bill and net migration: {_yoy_plain(dwp_bill_mig.get('yoy_r'))}. "
                    f"Universal Credit spend: {_yoy_plain(uc_spend_mig.get('yoy_r'))}. "
                    "This is the DWP bill, not a split by immigration status."
                ),
                "degree": "The bill is real; these tables do not name who received it",
                "tone": "info",
            },
            {
                "id": "other_benefits",
                "group": "The bill",
                "nest": 0,
                "claim": "Housing Benefit, PIP and the State Pension are migrant costs too",
                "finding": (
                    f"Housing Benefit excluding Universal Credit, latest {dwp_hb[0] if dwp_hb else '—'}: "
                    f"{billions(dwp_hb[1]) if dwp_hb else '—'}. "
                    f"PIP: {billions(dwp_pip[1]) if dwp_pip else '—'}. "
                    f"State Pension: {billions(dwp_pension[1]) if dwp_pension else '—'}. "
                    "None of these lines is published by immigration status. DWP stopped the old nationality-at-NI-registration claimant series because it was not nationality at the point of claiming."
                ),
                "degree": "These tables don't cover that split",
                "tone": "warning",
            },
            {
                "id": "nrpf_gap",
                "group": "Who is excluded",
                "nest": 0,
                "claim": "People here illegally are still claiming the full range of state benefits",
                "finding": (
                    "No recourse to public funds is a legal exclusion, not a count of zero cost. "
                    "Asylum support is Home Office, not DWP. Child Benefit, tax credits and Northern Ireland are not in the UC table. "
                    "There is no official benefits spend for people here without permission, because there is no official stock of that group."
                ),
                "degree": "These tables don't cover that",
                "tone": "warning",
            },
            {
                "id": "asylum_bills_uc",
                "group": "Who is excluded",
                "nest": 0,
                "claim": "Asylum seekers get the same benefits as citizens, including bills paid",
                "finding": (
                    "While a claim is outstanding they generally cannot claim Universal Credit. "
                    "Destitute claimants get Home Office support instead. "
                    + (
                        f"On 31 March {supported[0]}, {people(supported[1])} people were on that support: "
                        f"{people(housed[1]) if housed else '—'} in Home Office housing"
                        f"{f' ({of_total(housed, supported)})' if housed and supported else ''}, "
                        f"{people(subsistence[1]) if subsistence else '—'} subsistence-only"
                        f"{f' ({of_total(subsistence, supported)})' if subsistence and supported else ''}. "
                        if supported
                        else ""
                    )
                    + "Gas, electricity and water in provided housing sit inside the Home Office contract, not this DWP caseload. "
                    "The UC refugee line is people granted protection, not people waiting. "
                    "See Public money for the stock and the ASRA bill."
                ),
                "degree": "Home Office support, not Universal Credit",
                "tone": "info",
            },
        ],
    }

    schools_chapter = {
        "answer": (
            "Not as an official count of immigrant pupils, and not as national overcrowding. "
            "English as an additional language is a language-at-home flag, not immigration. "
            "Pupils in excess of capacity are a small share of places, and that leftover is smaller than it was. "
            "Pupils with English as an additional language had higher Attainment 8 than pupils with English as a first language. "
            "These tables do not count nationality, illegal status, or asylum children in schools."
        ),
        "scope": (
            "This chapter is schools in England. The January census is lined up with year ending March. "
            "Capacity is 1 May. GCSEs are the summer of that academic year. "
            "First language is not immigration status. Independent schools are left out of the language totals."
        ),
        "layers": [
            {"id": "language", "label": "Language", "href": "#schools-language"},
            {"id": "capacity", "label": "Places", "href": "#schools-places"},
            {"id": "exams", "label": "Exams", "href": "#schools-exams"},
            {"id": "gap", "label": "What is missing", "href": "#schools-gap"},
        ],
        "glossary": [
            {
                "term": "EAL",
                "text": "English as an additional language. The school census flag for a first language other than English at home. Not English proficiency, not nationality, and not a good proxy for recent immigration.",
            },
            {
                "term": "January census",
                "text": "A count of pupils in state-funded schools in England in January. Academic year 2025/26 is January 2026, lined up with year ending March 2026.",
            },
            {
                "term": "Excess capacity",
                "text": "Pupils in places that exceed a school’s reported capacity on 1 May. The Department for Education says this is not overcrowding. Unfilled places are a larger leftover.",
            },
            {
                "term": "Attainment 8",
                "text": "An average point score across eight GCSEs. First language is not immigration status. 2020–2022 exams were disrupted.",
            },
        ],
        "claims": [
            {
                "id": "eal_immigrants",
                "group": "Language",
                "nest": 0,
                "claim": "One in five pupils is an immigrant, and that share is soaring",
                "finding": (
                    f"In {eal_share[0] if eal_share else '—'}, {eal_share[1] if eal_share else '—'}% of pupils had a first language other than English"
                    f"{f', {people(eal_n[1])} children' if eal_n else ''}"
                    f"{f', up from {eal_2018}% in 2018' if eal_2018 is not None else ''}. "
                    f"From 2018, EAL share {pct('dfe_eal_share', eal_pat)}; EAL headcount {pct('dfe_eal_headcount', eal_pat)}. "
                    "That is a language flag. DfE says it is not a good proxy for recent immigration. Independent schools are excluded."
                ),
                "degree": "A language count, not immigrant pupils",
                "tone": "info",
            },
            {
                "id": "eal_lock",
                "group": "Language",
                "nest": 0,
                "claim": "Net migration is driving the rise in pupils who do not speak English at home",
                "finding": (
                    f"Pupils with English as an additional language and net migration: {_yoy_plain(eal_mig.get('yoy_r'))}. "
                    "Two slow climbs can look related. The leftover wiggles do not make this a cause, and the object is still language, not immigration."
                ),
                "degree": "The numbers don't lock this to immigration",
                "tone": "success",
            },
            {
                "id": "overcrowding",
                "group": "Places",
                "nest": 0,
                "claim": "Immigration has overcrowded English schools",
                "finding": (
                    f"In {excess[0] if excess else '—'}, {people(excess[1]) if excess else '—'} pupils were in places above reported capacity"
                    f"{f' ({excess_pct[1]}% of pupils)' if excess_pct else ''}"
                    f"{f', down from {people(excess_2013)} in 2013' if excess_2013 is not None else ''}. "
                    f"{f'Unfilled places were {unfilled[1]}%.' if unfilled else ''} "
                    f"Pupils over capacity and net migration: {_yoy_plain(excess_mig.get('yoy_r'))}. "
                    "A matching wiggle does not turn half a percent into overcrowding. "
                    "DfE says excess is not overcrowding. This is not a migrant-pupil count. 2020 is missing because the survey was cancelled."
                ),
                "degree": "Not national overcrowding",
                "tone": "success",
            },
            {
                "id": "places_eal",
                "group": "Language",
                "nest": 0,
                "claim": "Local authorities with more people born abroad have more immigrant children in school",
                "finding": _place_finding(
                    eal_place,
                    "pupils who speak English as an additional language",
                    grain="education authorities in England",
                    unit="%",
                )
                + " English as an additional language is a language-at-home flag, not immigrant children.",
                "degree": eal_lad_degree,
                "tone": eal_lad_tone,
            },
            {
                "id": "places_capacity",
                "group": "Places",
                "nest": 0,
                "claim": "Schools are overcrowded in communities with more people born abroad",
                "finding": _place_finding(
                    cap_place,
                    "pupils in schools over capacity",
                    grain="education authorities in England",
                    unit="%",
                )
                + " DfE says this leftover is not overcrowding.",
                "degree": cap_lad_degree,
                "tone": cap_lad_tone,
            },
            {
                "id": "eal_results",
                "group": "Exams",
                "nest": 0,
                "claim": "Pupils who do not speak English at home are dragging down GCSE results",
                "finding": (
                    f"In {att8_eal[0] if att8_eal else '—'}, average Attainment 8 was {att8_eal[1] if att8_eal else '—'} for EAL pupils "
                    f"and {att8_eng[1] if att8_eng else '—'} for pupils with English as a first language. "
                    f"{f'Grade 5 or above in English and maths: {em95_eal[1]}% EAL, {em95_eng[1]}% English first language. ' if em95_eal and em95_eng else ''}"
                    f"From 2019, EAL Attainment 8 {pct('dfe_ks4_att8_eal', ks4_pat)}; English first language {pct('dfe_ks4_att8_english', ks4_pat)}. "
                    "First language is not immigration status. 2020–2022 exams were a different system."
                    + (
                        " Academic year 2025/26 is the provisional release."
                        if att8_eal and att8_eal[0] == "2026"
                        else ""
                    )
                ),
                "degree": "EAL pupils scored higher, not lower",
                "tone": "success",
            },
            {
                "id": "schools_gap",
                "group": "What is missing",
                "nest": 0,
                "claim": "We can still count immigrant children, illegal pupils, and asylum children in schools",
                "finding": (
                    "These files do not give nationality, immigration status, or an illegal-pupil total. "
                    "They do not give a separate official count of children seeking asylum on the school roll. "
                    "Ethnicity is not immigration. Local leftover in places is tested against Census birthplace in this chapter; it is still not a migrant-pupil count."
                ),
                "degree": "These tables don't cover that",
                "tone": "warning",
            },
        ],
    }

    cohesion_chapter = {
        "answer": (
            "Not as an official immigration measure, and not as a collapse in belonging. "
            "About six in ten adults in England still say they belong to their neighbourhood. "
            "About eight in ten still say people from different backgrounds get on well locally. "
            "About four in ten say many neighbours can be trusted. Those shares have not crashed. "
            "The questions are not about immigration status, and 2022/23 is missing."
        ),
        "scope": (
            "This chapter is community life in England, adults aged 16+. "
            "Recent survey years cover October to March, lined up with year ending March of the end year. "
            "2025/26 is the Community and Engagement Survey; earlier years are the Community Life Survey. "
            "2022/23 is not on this timeseries. Different backgrounds is not immigration."
        ),
        "layers": [
            {"id": "belonging", "label": "Belonging", "href": "#cohesion-belonging"},
            {"id": "backgrounds", "label": "Different backgrounds", "href": "#cohesion-backgrounds"},
            {"id": "trust", "label": "Trust", "href": "#cohesion-trust"},
            {"id": "gap", "label": "What is missing", "href": "#cohesion-gap"},
        ],
        "glossary": [
            {
                "term": "Belonging",
                "text": "Share who feel they belong very or fairly strongly to their immediate neighbourhood. England, adults 16+. Not an immigration question.",
            },
            {
                "term": "Different backgrounds",
                "text": "The official cohesion question: whether people from different backgrounds get on well in the local area. Not visa status, and not ‘immigrants’. People who say everyone locally is from the same background are left out of this percentage.",
            },
            {
                "term": "Neighbourhood trust",
                "text": "Share who say many people in the neighbourhood can be trusted. Not trust in migrants.",
            },
            {
                "term": "Community Life Survey",
                "text": "A DCMS survey of adults in England, continued for 2025/26 as the Community and Engagement Survey. Method and questionnaire changes, and a missing 2022/23 year, mean the long run is related years rather than one series.",
            },
        ],
        "claims": [
            {
                "id": "belonging_collapse",
                "group": "Belonging",
                "nest": 0,
                "claim": "Immigration has destroyed people’s sense of belonging",
                "finding": (
                    f"In {belong[0] if belong else '—'}, {belong[1] if belong else '—'}% felt they belonged very or fairly strongly"
                    f"{f', compared with {belong_2019}% in 2019' if belong_2019 is not None else ''}. "
                    f"From 2019, belonging {pct('cls_belonging', belong_pat)}. "
                    f"Belonging and net migration: {_yoy_plain(belonging_mig.get('yoy_r'))}. "
                    "This is a neighbourhood question in England, not an immigration status split. 2023 is missing."
                ),
                "degree": "Belonging did not collapse",
                "tone": "success",
            },
            {
                "id": "backgrounds_fail",
                "group": "Different backgrounds",
                "nest": 0,
                "claim": "People from different backgrounds no longer get on in our communities",
                "finding": (
                    f"In {get_along[0] if get_along else '—'}, {get_along[1] if get_along else '—'}% agreed that people from different backgrounds get on well locally"
                    f"{f', compared with {get_along_2019}% in 2019' if get_along_2019 is not None else ''}. "
                    f"From 2019, that share {pct('cls_get_along', along_pat)}. "
                    f"That share and net migration: {_yoy_plain(get_along_mig.get('yoy_r'))}. "
                    "Different backgrounds is not immigration. People who say everyone locally is from the same background are excluded from this percentage."
                ),
                "degree": "Most people still say they get on",
                "tone": "success",
            },
            {
                "id": "trust_collapse",
                "group": "Trust",
                "nest": 0,
                "claim": "Neighbourhood trust has collapsed because of immigration",
                "finding": (
                    f"In {trust[0] if trust else '—'}, {trust[1] if trust else '—'}% said many people in the neighbourhood can be trusted"
                    f"{f', compared with {trust_2019}% in 2019' if trust_2019 is not None else ''}. "
                    f"From 2019, that share {pct('cls_trust', trust_pat)}. "
                    f"Trust and net migration: {_yoy_plain(trust_mig.get('yoy_r'))}. "
                    "This is trust in neighbours, not a migrant-trust series."
                ),
                "degree": "Trust did not collapse",
                "tone": "success",
            },
            {
                "id": "cohesion_gap",
                "group": "What is missing",
                "nest": 0,
                "claim": "This proves immigration has, or has not, broken community life",
                "finding": (
                    "These questions are not about immigration status, visas, or people here without permission. "
                    "England only, adults 16+. Method changes and a missing 2022/23 year mean this is not one clean run. "
                    "A local-authority boost exists for recent years only; it is not joined here to Census share born abroad. "
                    "Feeling unsafe walking after dark is a different survey (the Crime Survey), not this chapter."
                ),
                "degree": "These tables don't cover that",
                "tone": "warning",
            },
        ],
    }

    housing_chapter = {
        "answer": (
            "Temporary accommodation in England is a real leftover, and it has climbed. "
            + (
                f"Housing waiting lists are also a real leftover: {people(wait_hh[1])} households on local authority registers in {wait_hh[0]}, "
                if wait_hh
                else "Housing waiting lists are also a real leftover. "
            )
            + "up from a trough after the Localism Act let councils set qualification criteria, and still below the pre-2012 peak. "
            "That stock is households on a register, not unique households still needing a home, not immigration status, and not new social lettings. "
            "New social lets still go mostly to UK-national lead tenants. The share from outside the UK and EEA rose — a shift in new lets, not a takeover of the stock. "
            + (
                f"Average private rent in England was £{people(rent_hh[1])} a month in {rent_hh[0]}. "
                if rent_hh
                else "Private rents in England climbed. "
            )
            + "That is a market price, not who pays. "
            + (
                f"Average house price in England was £{people(hpi_hh[1])} in {hpi_hh[0]}. "
                if hpi_hh
                else "England house prices climbed. "
            )
            + "That is sold-home prices, not rents, not waiting lists, and not who bought. "
            "Census overcrowding is higher in places with more people born abroad, and higher still in mixed-birth households. "
            "Country of birth is not immigration status. Nationality of a new tenant is not people here illegally. "
            "These tables do not count people here illegally in housing."
        ),
        "scope": (
            "This chapter is housing pressure that official tables can name. "
            "Temporary accommodation is a 31 March stock in England. Homelessness duties are a financial-year flow from 2018/19. "
            "Housing waiting lists are households on local authority registers at 31 March (1 April for years to 2018). "
            "New social lettings are a financial-year flow of tenancies, by nationality of the lead tenant. "
            "Private rents are the ONS Price Index of Private Rents in March, England, for the stock of tenancies. "
            "House prices are the UK House Price Index for England in March: homes that sold. "
            "Census overcrowding is the bedroom standard on 21 March 2021. "
            "Asylum hotels stay in Public money."
        ),
        "layers": [
            {"id": "ta", "label": "Temporary accommodation", "href": "#housing-ta"},
            {"id": "lets", "label": "New social lettings", "href": "#housing-lets"},
            {"id": "wait", "label": "Waiting lists", "href": "#housing-wait"},
            {"id": "rent", "label": "Private rents", "href": "#housing-rent"},
            {"id": "prices", "label": "House prices", "href": "#housing-hpi"},
            {"id": "overcrowd", "label": "Overcrowding", "href": "#housing-overcrowd"},
            {"id": "birth", "label": "Who lives crowded", "href": "#housing-birth"},
            {"id": "gap", "label": "What is missing", "href": "#housing-gap"},
        ],
        "glossary": [
            {
                "term": "Temporary accommodation",
                "text": "Households English councils were housing on 31 March under a statutory homelessness duty. Not people, not Home Office asylum hotels, and not the unauthorised population. The duty-owing authority can place households out of area.",
            },
            {
                "term": "Homelessness duty",
                "text": "Households assessed as owed a prevention or relief duty in the financial year. A flow of assessments, not the stock in temporary accommodation. H-CLIC from 2018/19.",
            },
            {
                "term": "Bedroom standard",
                "text": "Census occupancy rating for bedrooms. −1 or less means fewer bedrooms than the standard says the household needs. Households, not people.",
            },
            {
                "term": "Mixed-birth household",
                "text": "A household with both UK-born and born-abroad members. That includes UK-born children. It is not an ‘immigrant household’ and not immigration status.",
            },
            {
                "term": "New social letting",
                "text": "A new tenancy from a local authority or private registered provider in the financial year ending March. England. Not the stock of people already in social housing, and not the waiting list.",
            },
            {
                "term": "Lead tenant nationality",
                "text": "CORE groups the lead tenant as UK national, EEA, or all other countries. Missing nationality is imputed. That is not visa status, not people here illegally, and not everyone in the household.",
            },
            {
                "term": "Housing register",
                "text": "Households on a local authority waiting list at 31 March (1 April for years to 2018). Not unique households still needing a home: lists are reviewed at different speeds, and a household can sit on more than one register. Council tenants seeking a transfer are left off; tenants of other social landlords who want to move are counted. The Localism Act 2011 let councils set who qualifies.",
            },
            {
                "term": "Private rent",
                "text": "ONS Price Index of Private Rents, average monthly rent in March. England for the national line; local authorities in England and Wales on the scatter. New and existing tenancies, not advertised-only. Not who pays, not visa status, and not Scotland or Northern Ireland.",
            },
            {
                "term": "House price",
                "text": "UK House Price Index average price in March. England for the national line; local authorities in England and Wales on the scatter. Homes that sold, not asking prices, not rents, not who bought, and not immigration status. Local-authority figures are smoothed.",
            },
        ],
        "claims": [
            {
                "id": "ta_crisis",
                "group": "Temporary accommodation",
                "nest": 0,
                "claim": "Immigration has created a temporary-accommodation crisis",
                "finding": (
                    f"In {ta_hh[0] if ta_hh else '—'}, {people(ta_hh[1]) if ta_hh else '—'} households were in temporary accommodation in England"
                    f"{f', up from {people(ta_2013)} in 2013' if ta_2013 is not None else ''}"
                    f"{f' and {people(ta_2019)} in 2019' if ta_2019 is not None else ''}. "
                    f"From 2019, that stock {pct('mhclg_ta_households', ta_pat)}. "
                    "This is a 31 March household stock under a homelessness duty. It is not asylum hotels, not people, and not immigration status. "
                    "H-CLIC replaced P1E after March 2018."
                ),
                "degree": "The leftover is real",
                "tone": "info",
            },
            {
                "id": "ta_lock",
                "group": "Temporary accommodation",
                "nest": 0,
                "claim": "Net migration is what fills temporary accommodation year to year",
                "finding": (
                    f"Temporary accommodation and net migration: {_yoy_plain(ta_mig.get('yoy_r'))}. "
                    f"Households owed a homelessness duty {pct('mhclg_homeless_duty', duty_pat)} from 2019"
                    f"{f'; latest {duty_hh[0]}: {people(duty_hh[1])}' if duty_hh else ''}. "
                    f"Duty owed and net migration: {_yoy_plain(duty_mig.get('yoy_r'))}. "
                    "Two climbs can look related. That is still not a cause, and the object is still a council duty, not immigrant households."
                ),
                "degree": "The numbers don't lock this to immigration",
                "tone": "success",
            },
            {
                "id": "lets_shift",
                "group": "New social lettings",
                "nest": 0,
                "claim": "Immigrants are taking social housing",
                "finding": (
                    (
                        f"UK-national lead tenants were {lets_uk_share[1]}% of new social lets in {lets_uk_share[0]}"
                        if lets_uk_share
                        else "UK-national lead tenants still get most new social lets"
                    )
                    + (
                        f", {people(lets_uk[1])} of {people(lets_total[1])} lettings"
                        if lets_uk and lets_total
                        else ""
                    )
                    + ". "
                    + (
                        f"The share whose lead tenant was from outside the UK and EEA was {lets_other_share_2013}% in 2013"
                        if lets_other_share_2013 is not None
                        else "The rest-of-world share of new lets was small in 2013"
                    )
                    + (
                        f", peaked at {lets_other_share_2024}% in 2024"
                        if lets_other_share_2024 is not None
                        else ""
                    )
                    + (
                        f", and was {lets_other_share[1]}% in {lets_other_share[0]}"
                        if lets_other_share
                        else ""
                    )
                    + (
                        f" ({people(lets_other[1])} lets"
                        if lets_other
                        else ""
                    )
                    + (
                        f", up from {people(lets_other_2013)} in 2013)"
                        if lets_other and lets_other_2013 is not None
                        else (")" if lets_other else "")
                    )
                    + ". That is a real shift in new lets, not a takeover of the social-housing stock. "
                    "Nationality of the lead tenant is not immigration status, not people here illegally, and not the waiting list."
                ),
                "degree": "A real shift in new lets, not a takeover",
                "tone": "info",
            },
            {
                "id": "lets_lock",
                "group": "New social lettings",
                "nest": 0,
                "claim": "Net migration is what fills rest-of-world social lets year to year",
                "finding": (
                    f"Rest-of-world new lets and net migration: {_yoy_plain(lets_other_mig.get('yoy_r'))}. "
                    f"That share of all new lets and net migration: {_yoy_plain(lets_share_mig.get('yoy_r'))}. "
                    "A matching wiggle is still not a cause. Total new lets can fall while the share from outside the UK and EEA rises."
                ),
                "degree": (
                    "The rises and falls tend to go together — still not a cause"
                    if (lets_share_mig.get("yoy_r") or 0) >= 0.2
                    else "The numbers don't lock this to immigration"
                ),
                "tone": "info" if (lets_share_mig.get("yoy_r") or 0) >= 0.2 else "success",
            },
            {
                "id": "wait_stock",
                "group": "Waiting lists",
                "nest": 0,
                "claim": "Immigrants are filling the housing waiting list",
                "finding": (
                    f"In {wait_hh[0] if wait_hh else '—'}, {people(wait_hh[1]) if wait_hh else '—'} households were on local authority housing registers in England"
                    f"{f', up from {people(wait_2019)} in 2019' if wait_2019 is not None else ''}"
                    f"{f' and down from {people(wait_2013)} in 2013' if wait_2013 is not None else ''}. "
                    f"From 2019, that stock {pct('mhclg_waiting_households', wait_pat)}. "
                    "The Localism Act 2011 let councils set qualification criteria; lists fell after 2012. That fall is a policy break, not immigration easing. "
                    "This is not unique households still needing a home. A household can sit on more than one register. Council tenants seeking a transfer are left off; tenants of other social landlords who want to move are counted. "
                    "Not immigration status, not new social lettings, and not temporary accommodation."
                ),
                "degree": "The leftover is real",
                "tone": "info",
            },
            {
                "id": "wait_lock",
                "group": "Waiting lists",
                "nest": 0,
                "claim": "Net migration is what fills the waiting list year to year",
                "finding": (
                    f"Waiting lists and net migration: {_yoy_plain(wait_mig.get('yoy_r'))}. "
                    "A climb from a trough can sit in the same years as high net migration without the year-to-year changes matching. "
                    "That is still not a cause, and the object is still a register of households, not immigrant households."
                ),
                "degree": (
                    "The rises and falls tend to go together — still not a cause"
                    if (wait_mig.get("yoy_r") or 0) >= 0.2
                    else "The numbers don't lock this to immigration"
                ),
                "tone": "info" if (wait_mig.get("yoy_r") or 0) >= 0.2 else "success",
            },
            {
                "id": "places_wait",
                "group": "Waiting lists",
                "nest": 0,
                "claim": "Councils with more people born abroad have longer waiting lists",
                "finding": _place_finding(
                    wait_place,
                    "households on housing waiting lists",
                    grain="local authorities in England",
                    unit="per 10,000",
                )
                + " This is the register, not unique need, and not immigration status.",
                "degree": wait_lad_degree,
                "tone": wait_lad_tone,
            },
            {
                "id": "rent_rise",
                "group": "Private rents",
                "nest": 0,
                "claim": "Immigration has driven up private rents",
                "finding": (
                    f"Average private rent in England was £{people(rent_hh[1]) if rent_hh else '—'} a month in {rent_hh[0] if rent_hh else '—'}"
                    f"{f', from £{people(rent_2015)} in 2015' if rent_2015 is not None else ''}. "
                    f"From 2015, that price {pct('ons_pipr_rent', rent_pat)}. "
                    "This is the ONS Price Index of Private Rents in March: a market price for the stock of tenancies, new and existing. "
                    "It is not who pays the rent, not advertised-only listings, and not immigration status."
                ),
                "degree": "The leftover is real",
                "tone": "info",
            },
            {
                "id": "rent_lock",
                "group": "Private rents",
                "nest": 0,
                "claim": "Net migration is what pushes rents up year to year",
                "finding": (
                    f"Private rents and net migration: {_yoy_plain(rent_mig.get('yoy_r'))}. "
                    "A long climb in rents can sit in the same years as high net migration without the year-to-year changes matching. "
                    "That is still not a cause, and the object is still a market price, not who paid it."
                ),
                "degree": (
                    "The rises and falls tend to go together — still not a cause"
                    if (rent_mig.get("yoy_r") or 0) >= 0.2
                    else "The numbers don't lock this to immigration"
                ),
                "tone": "info" if (rent_mig.get("yoy_r") or 0) >= 0.2 else "success",
            },
            {
                "id": "places_rent",
                "group": "Private rents",
                "nest": 0,
                "claim": "Councils with more people born abroad have higher rents because of immigration",
                "finding": _place_finding(
                    rent_place,
                    "costly private rents",
                    grain="local authorities in England and Wales",
                    unit="£ a month",
                )
                + " London sits under this. Country of birth is not who pays the rent.",
                "degree": rent_lad_degree,
                "tone": rent_lad_tone,
            },
            {
                "id": "hpi_rise",
                "group": "House prices",
                "nest": 0,
                "claim": "Immigration has driven up house prices",
                "finding": (
                    f"Average house price in England was £{people(hpi_hh[1]) if hpi_hh else '—'} in {hpi_hh[0] if hpi_hh else '—'}"
                    f"{f', from £{people(hpi_2015)} in 2015' if hpi_2015 is not None else ''}. "
                    f"From 2015, that price {pct('uk_hpi_england', hpi_pat)}. "
                    "This is the UK House Price Index in March: a sold-home average, not asking prices, not rents, and not who bought. "
                    "It is not immigration status."
                ),
                "degree": "The leftover is real",
                "tone": "info",
            },
            {
                "id": "hpi_lock",
                "group": "House prices",
                "nest": 0,
                "claim": "Net migration is what pushes house prices up year to year",
                "finding": (
                    f"House prices and net migration: {_yoy_plain(hpi_mig.get('yoy_r'))}. "
                    "A long climb in sold-home prices can sit in the same years as high net migration without the year-to-year changes matching. "
                    "That is still not a cause, and the object is still a market price, not who bought."
                ),
                "degree": (
                    "The rises and falls tend to go together — still not a cause"
                    if (hpi_mig.get("yoy_r") or 0) >= 0.2
                    else "The numbers don't lock this to immigration"
                ),
                "tone": "info" if (hpi_mig.get("yoy_r") or 0) >= 0.2 else "success",
            },
            {
                "id": "places_hpi",
                "group": "House prices",
                "nest": 0,
                "claim": "Councils with more people born abroad have higher house prices because of immigration",
                "finding": _place_finding(
                    hpi_place,
                    "costly house prices",
                    grain="local authorities in England and Wales",
                    unit="£",
                )
                + " London sits under this. Country of birth is not who bought.",
                "degree": hpi_lad_degree,
                "tone": hpi_lad_tone,
            },
            {
                "id": "places_ta",
                "group": "Temporary accommodation",
                "nest": 0,
                "claim": "Councils with more people born abroad are dumping households into temporary accommodation",
                "finding": _place_finding(
                    ta_place,
                    "households in temporary accommodation",
                    grain="local authorities in England",
                    unit="per 10,000",
                )
                + " The authority that owes the duty can place households out of area. This is not Home Office asylum support.",
                "degree": ta_lad_degree,
                "tone": ta_lad_tone,
            },
            {
                "id": "overcrowd_national",
                "group": "Overcrowding",
                "nest": 0,
                "claim": "Immigration has overcrowded English homes",
                "finding": (
                    f"On Census Day 2021, {eng_crowd_share}% of households in England were overcrowded on the bedroom standard"
                    f"{f' ({people(eng_crowd_n)} of {people(eng_crowd_hh)} households)' if eng_crowd_hh else ''}. "
                    "That is households with fewer bedrooms than the standard, not people sleeping in shifts, and not this year’s arrivals. "
                    "English Housing Survey overcrowding is a different, three-year combined estimate and is not on this clock."
                ),
                "degree": "A household stock on one day, not a migrant count",
                "tone": "info",
            },
            {
                "id": "places_overcrowd",
                "group": "Overcrowding",
                "nest": 0,
                "claim": "Communities with more people born abroad are the overcrowded ones",
                "finding": _place_finding(
                    overcrowd_place,
                    "overcrowded homes",
                    grain="local authorities in England and Wales",
                    unit="%",
                )
                + " Two Census stocks on the same day. Households versus people. Not a cause, and not immigration status.",
                "degree": overcrowd_lad_degree,
                "tone": overcrowd_lad_tone,
            },
            {
                "id": "birth_mix",
                "group": "Who lives crowded",
                "nest": 0,
                "claim": "Immigrant households are the overcrowded ones",
                "finding": (
                    f"In England, {uk_crowd.get('share', '—')}% of households where everyone was born in the UK were overcrowded. "
                    f"{out_crowd.get('share', '—')}% where everyone was born outside the UK. "
                    f"{mix_crowd.get('share', '—')}% of mixed-birth households. "
                    "Mixed is the highest, and mixed includes UK-born members — often children. "
                    "Country of birth is not visa status. Tenure, household size, and London sit under this and are not controlled."
                ),
                "degree": "A real Census cross, not an immigrant-household count",
                "tone": "info",
            },
            {
                "id": "housing_gap",
                "group": "What is missing",
                "nest": 0,
                "claim": "This is the housing taken by people here illegally",
                "finding": (
                    "These files do not split temporary accommodation, waiting lists, private rents, house prices or overcrowding by immigration status. "
                    "They do not count people here illegally in housing. "
                    "Private rents are a market price, not who pays. "
                    "House prices are sold-home prices, not who bought. "
                    "Social lettings by nationality of the lead tenant are above: new lets, not the stock. "
                    "Waiting lists are households on a register, not unique need. "
                    "Asylum hotels are Home Office support, in Public money, not council housing."
                ),
                "degree": "These tables don't cover that",
                "tone": "warning",
            },
        ],
    }

    grants_chapter = {
        "answer": (
            "Community Fund awards are a real flow of Lottery pounds. "
            "The slice whose titles name refugees, asylum or migrants is small, and it is still grants to organisations already here — not people arriving, not visas, and not the Home Office asylum bill. "
            "Religious giving is not in these files."
        ),
        "scope": (
            "This chapter is National Lottery Community Fund awards, year ending March, United Kingdom. "
            "The refugee-named slice is our filter on title, description and recipient name. "
            "Home Office asylum spend stays in Public money. Charity Commission income is a snapshot, not this clock."
        ),
        "layers": [
            {"id": "lottery", "label": "Community Fund awards", "href": "#grants-lottery"},
            {"id": "places", "label": "Local authorities", "href": "#grants-places"},
            {"id": "gap", "label": "What is missing", "href": "#grants-gap"},
        ],
        "glossary": [
            {
                "term": "Community Fund award",
                "text": "A grant from the National Lottery Community Fund, by award date rolled to year ending March. Pounds to an organisation already in the UK. Not a visa, not a person arriving, and not Home Office asylum support.",
            },
            {
                "term": "Refugee-named filter",
                "text": "Awards whose title, description or recipient name matches refugee, asylum, migrant or immigration. Our grouping, like offence codes, not an official refugee-grant flag.",
            },
            {
                "term": "Religious charities",
                "text": "The Charity Commission has a class for religious activities. It has no asylum-seeker class. These Lottery files do not name religion. Church collections and private donations are not here.",
            },
        ],
        "claims": [
            {
                "id": "lottery_pays_entry",
                "group": "Community Fund awards",
                "nest": 0,
                "claim": "The National Lottery is paying to bring people into the UK",
                "finding": (
                    (
                        f"Community Fund awards were {money(tnl_total[1])} in {tnl_total[0]}"
                        if tnl_total
                        else "Community Fund awards are a flow of pounds."
                    )
                    + (
                        f", {pct('tnl_grants_gbp', tnl_pat)} from 2013. "
                        if tnl_pat.get("tnl_grants_gbp")
                        else ". "
                    )
                    + (
                        f"The refugee-named slice was {money(tnl_refugee[1])}"
                        if tnl_refugee
                        else "The refugee-named slice is a small leftover"
                    )
                    + (
                        f" ({tnl_share[1]}% of the Fund, {people(tnl_refugee_count[1])} awards)"
                        if tnl_share and tnl_refugee_count
                        else ""
                    )
                    + ". That is grants to organisations already here, not people arriving, not visas, and not the Home Office asylum bill."
                ),
                "degree": "The object is grants, not immigration",
                "tone": "success",
            },
            {
                "id": "tnl_lock",
                "group": "Community Fund awards",
                "nest": 0,
                "claim": "Net migration is what fills refugee-named Lottery grants year to year",
                "finding": (
                    f"Refugee-named Lottery grants and net migration: {_yoy_plain(tnl_refugee_mig.get('yoy_r'))}. "
                    f"The whole Community Fund: {_yoy_plain(tnl_total_mig.get('yoy_r'))}. "
                    "Two climbs can look related. A matching wiggle is still not a cause, and the object is still pounds, not people."
                ),
                "degree": (
                    "The rises and falls tend to go together — still not a cause"
                    if (tnl_refugee_mig.get("yoy_r") or 0) >= 0.2
                    else "The numbers don't lock this to immigration"
                ),
                "tone": "info" if (tnl_refugee_mig.get("yoy_r") or 0) >= 0.2 else "success",
            },
            {
                "id": "places_grants",
                "group": "Local authorities",
                "nest": 0,
                "claim": "Councils with more people born abroad are where Lottery money funds immigration",
                "finding": _place_finding(
                    grant_place,
                    "refugee-named Lottery grants",
                    grain="local authorities in England and Wales",
                    unit="£ per resident",
                )
                + " Recipient local authority is where the organisation is registered, not who arrived. This is not Home Office asylum support.",
                "degree": grant_lad_degree,
                "tone": grant_lad_tone,
            },
            {
                "id": "religious_funding",
                "group": "Religious charities",
                "nest": 0,
                "claim": "Religious charities are funding immigration into the UK",
                "finding": (
                    "The Charity Commission classifies what a charity does — including religious activities — and who it helps. "
                    "Who it helps has no asylum-seeker or refugee class. "
                    "These Lottery files do not name religion. Church collections and private donations are not in this chapter."
                ),
                "degree": "These tables don't cover that",
                "tone": "warning",
            },
            {
                "id": "grants_gap",
                "group": "What is missing",
                "nest": 0,
                "claim": "This is the full picture of charity money behind immigration",
                "finding": (
                    "The wider DCMS Lottery database covers other distributors, but DCMS says it is not official statistics. "
                    "Private donations, church collections, and grants by other charities are not here. "
                    "These files do not count people here illegally."
                ),
                "degree": "These tables don't cover that",
                "tone": "warning",
            },
        ],
    }

    open_domain = "overview"
    open_chapter = {
        "answer": "",
        "scope": "",
        "layers": [],
        "glossary": [],
        "claims": [],
    }
    brief = {
        "title": "Negative impact?",
        "items": [
            {
                "id": "crime",
                "href": "#crime-overall",
                "label": "Crime",
                "call": "No",
                "tone": "success",
                "text": (
                    "Police-force areas with more people born abroad do not have more recorded crime. "
                    "Recorded crime rose; that is not who offended."
                ),
            },
            {
                "id": "money",
                "href": "#public-money-spend",
                "label": "Public money",
                "call": "Yes",
                "tone": "warning",
                "text": (
                    (
                        f"Home Office asylum support was {billions(asra[1])} in {asra[0]} — a real departmental bill, not all UK tax. "
                        if asra
                        else "Home Office asylum support is a real departmental bill, not all UK tax. "
                    )
                    + "That bill includes contracted housing, so utilities sit inside it, not a separate benefits line. "
                    + "There is no official NHS or illegal-migrant cost total."
                ),
            },
            {
                "id": "work",
                "href": "#work-jobs",
                "label": "Work",
                "call": "No",
                "tone": "success",
                "text": (
                    "UK payroll jobs and real weekly pay did not fall. "
                    "Work and study visas spiked, then fell. These files do not count illegal working."
                ),
            },
            {
                "id": "benefits",
                "href": "#benefits-caseload",
                "label": "Benefits",
                "call": "No",
                "tone": "success",
                "text": (
                    f"About {round(cta_share)}% of Universal Credit is British, Irish, or right of abode. "
                    if cta_share is not None
                    else "Most people on Universal Credit are British, Irish, or right of abode. "
                )
                + "The DWP bill is mostly State Pension, and is not split by immigration status.",
            },
            {
                "id": "schools",
                "href": "#schools-language",
                "label": "Schools",
                "call": "No",
                "tone": "success",
                "text": (
                    "A language spoken at home is not immigrant children. "
                    "Pupils over school capacity are a small leftover, and not higher where more people were born abroad."
                ),
            },
            {
                "id": "cohesion",
                "href": "#cohesion-belonging",
                "label": "Cohesion",
                "call": "Need more data",
                "tone": "info",
                "text": (
                    f"About {belong[1]:.0f}% felt they belonged to their neighbourhood. "
                    if belong
                    else "Most people felt they belonged to their neighbourhood. "
                )
                + "The official cohesion question is not about immigration.",
            },
            {
                "id": "housing",
                "href": "#housing-ta",
                "label": "Housing",
                "call": "Maybe",
                "tone": "warning",
                "text": (
                    "Councils with more people born abroad have more households in temporary accommodation, "
                    "more households on waiting lists, higher private rents, higher house prices, and more overcrowding. "
                    "That is a place pattern, not a cause, and not immigration status."
                ),
            },
            {
                "id": "grants",
                "href": "#grants-lottery",
                "label": "Lottery grants",
                "call": "No",
                "tone": "info",
                "text": (
                    "Lottery grants whose titles name refugees are pounds to organisations already here, not people arriving. "
                    "Religious giving is not in these files."
                ),
            },
            {
                "id": "illegal",
                "href": "#returns-detention",
                "label": "People here illegally",
                "call": "Need more data",
                "tone": "info",
                "text": (
                    "These files count detections on arrival, returns from the UK, and people in detention on 31 March. "
                    "They do not count how many people are here without permission, or illegal working."
                ),
            },
            {
                "id": "nhs",
                "href": "#nhs-spend",
                "label": "NHS",
                "call": "Need more data",
                "tone": "info",
                "text": (
                    "There is no official NHS spend by immigration status. "
                    "The Immigration Health Surcharge is a visa fee, not an NHS cost line."
                ),
            },
        ],
        "missing": "A place pattern is not a cause. Matching numbers still cannot name one.",
    }
    return {
        "asked": "Is immigration negatively impacting the UK and our communities?",
        "headline": (
            "Not as a crime wave, a jobs wipeout, or a benefits takeover. "
            "A Home Office asylum bill is real, and housing pressure is higher in places with more people born abroad. "
            "The files still cannot count people here illegally. Matching numbers is not a cause."
        ),
        "rule": "Official UK files, lined up to year ending March. They can name leftovers. They cannot name a cause.",
        "can_take": (
            "We asked whether immigration — named as net migration, legal visas, humanitarian routes, or people born abroad — "
            "shows up as worse crime, weaker pay, a benefits takeover, overcrowded schools, collapsing belonging, "
            "a housing squeeze, or Lottery money for refugees. And what the files still fail to count, especially people here illegally."
        ),
        "title": "Is immigration negatively impacting the UK and our communities?",
        "open_domain": open_domain,
        "brief": brief,
        "answer": open_chapter["answer"],
        "scope": open_chapter["scope"],
        "domains": [
            {"id": "overview", "label": "The answer", "status": "open", "href": "#brief"},
            {"id": "crime", "label": "Crime", "status": "open", "href": "#crime-overall"},
            {"id": "money", "label": "Public money", "status": "open", "href": "#public-money-spend"},
            {"id": "work", "label": "Work and wages", "status": "open", "href": "#work-jobs"},
            {"id": "benefits", "label": "Benefits", "status": "open", "href": "#benefits-caseload"},
            {"id": "schools", "label": "Schools", "status": "open", "href": "#schools-language"},
            {"id": "cohesion", "label": "Cohesion", "status": "open", "href": "#cohesion-belonging"},
            {"id": "housing", "label": "Housing", "status": "open", "href": "#housing-ta"},
            {"id": "grants", "label": "Lottery grants", "status": "open", "href": "#grants-lottery"},
        ],
        "layers": open_chapter["layers"],
        "glossary": open_chapter["glossary"],
        "claims": open_chapter["claims"],
        "chapters": {
            "crime": crime_chapter,
            "money": money_chapter,
            "work": work_chapter,
            "benefits": benefits_chapter,
            "schools": schools_chapter,
            "cohesion": cohesion_chapter,
            "housing": housing_chapter,
            "grants": grants_chapter,
        },
    }

def _write_wide_csv(years: list[str], series_out: list[dict]) -> None:
    path = CANONICAL / "aligned_wide.csv"
    fieldnames = ["ye_march"] + [s["id"] for s in series_out]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for i, year in enumerate(years):
            row = {"ye_march": year}
            for series in series_out:
                value = series["values"][i]
                row[series["id"]] = "" if value is None else int(value) if value == int(value) else value
            writer.writerow(row)
