from __future__ import annotations

import csv
import io
import re
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from .catalog import CANONICAL, EXCLUDED_FORCES, RAW, WEB_DATA, offence_code_sets
from .tables import dump_json, iter_ods_sheet_rows, iter_xlsx_records, iter_xlsx_rows, read_xlsx_sheet, xlsx_sheet_names

PRC_GROUP_IDS = {
    "Violence against the person": "prc_violence",
    "Theft offences": "prc_theft",
    "Sexual offences": "prc_sexual_all",
    "Criminal damage and arson": "prc_damage",
    "Public order offences": "prc_public_order",
    "Drug offences": "prc_drugs",
    "Robbery": "prc_robbery",
    "Possession of weapons offences": "prc_weapons",
    "Miscellaneous crimes against society": "prc_misc",
    "Fraud offences": "prc_fraud",
}
FRAUD_GROUP = "Fraud offences"
YEAR_SHEET = re.compile(r"^\d{4}_\d{2}$")
FY = re.compile(r"^(\d{4})/(\d{2})$")
YE = re.compile(r"YE\s+(Jan|Mar|Jun|Sep|Dec)\s+(\d{2})")
QTR = re.compile(r"^(\d{4})\s*Q([1-4])$")
MAR_PERIOD = re.compile(r"Mar\s+(\d{4})")
EXCEL_EPOCH = date(1899, 12, 30)


def financial_year_to_ye_march(label: str) -> int | None:
    match = FY.match(label.strip())
    if not match:
        return None
    start = int(match.group(1))
    end = int(match.group(2))
    end += 2000 if end < 100 else 0
    if end != start + 1:
        return None
    return end


def parse_ye_period(label: str) -> tuple[str, int] | None:
    match = YE.search(label.replace("\n", " "))
    if not match:
        return None
    month, year = match.group(1), int(match.group(2))
    year += 2000 if year < 100 else 0
    return month, year


def quarter_to_ye_march(label: str) -> int | None:
    match = QTR.match(label.strip())
    if not match:
        return None
    year, quarter = int(match.group(1)), int(match.group(2))
    return year if quarter == 1 else year + 1


def _excel_date(raw: str) -> date | None:
    text = (raw or "").strip()
    if re.fullmatch(r"\d+(\.\d+)?", text) and float(text) > 20000:
        return EXCEL_EPOCH + timedelta(days=int(float(text)))
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", text)
    if match:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    return None


def _numeric(raw: str) -> float | None:
    text = (raw or "").strip()
    if not text or text.startswith("["):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _keep_force(name: str) -> bool:
    key = name.strip().lower()
    if not key or key in EXCLUDED_FORCES:
        return False
    if "total" in key:
        return False
    return True


def extract_prc_csa(path: Path | None = None) -> list[dict]:
    path = path or RAW / "prc-pfa-mar2013-onwards.ods"
    codes = offence_code_sets()
    contact = codes["identifiable_contact"]
    images = codes["image_related"]
    rape_adult = codes["adult_rape"]
    wanted = contact | images
    group_totals: dict[tuple[str, str], float] = defaultdict(float)
    crime_totals: dict[str, float] = defaultdict(float)
    csa_totals: dict[tuple[str, str], float] = defaultdict(float)
    rape_totals: dict[str, float] = defaultdict(float)
    force_crime: dict[tuple[str, str], float] = defaultdict(float)
    force_csa: dict[tuple[str, str], float] = defaultdict(float)
    quarters_seen: dict[str, set[str]] = defaultdict(set)
    forces_seen: set[str] = set()
    header = None
    for sheet, row_i, cells in iter_ods_sheet_rows(path):
        if not YEAR_SHEET.match(sheet or ""):
            continue
        if row_i == 0:
            header = {name: idx for idx, name in enumerate(cells) if name}
            continue
        if not header:
            continue
        try:
            force = re.sub(r"\(\)$", "", cells[header["Force Name"]]).strip()
            code = cells[header["Offence Code"]]
            raw_n = cells[header["Number of Offences"]]
            fy = cells[header["Financial Year"]]
            offence_group = cells[header["Offence Group"]]
            quarter_idx = header.get("Financial Quarter")
            quarter = cells[quarter_idx].strip() if quarter_idx is not None and quarter_idx < len(cells) else ""
        except (KeyError, IndexError):
            continue
        if fy and quarter:
            quarters_seen[fy].add(quarter)
        if not _keep_force(force):
            continue
        try:
            n = float(raw_n)
        except (TypeError, ValueError):
            continue
        forces_seen.add(force)
        group_totals[(fy, offence_group)] += n
        if offence_group != FRAUD_GROUP:
            crime_totals[fy] += n
            force_crime[(fy, force)] += n
        if code in wanted:
            group = "images" if code in images else "contact"
            csa_totals[(fy, group)] += n
            csa_totals[(fy, "identifiable")] += n
            if group == "contact":
                force_csa[(fy, force)] += n
        if code in rape_adult:
            rape_totals[fy] += n

    CANONICAL.mkdir(parents=True, exist_ok=True)
    (CANONICAL / "prc_forces_used.txt").write_text(
        "\n".join(sorted(forces_seen)) + "\n", encoding="utf-8"
    )

    def row(series_id: str, fy: str, value: float, geo_name="England and Wales", geo_code="E92000001+W92000004", geo_type="country_pair") -> dict | None:
        ye = financial_year_to_ye_march(fy)
        if ye is None:
            return None
        # A financial year with fewer than four quarters is not a year ending March.
        if quarters_seen and len(quarters_seen.get(fy, ())) < 4:
            return None
        return {
            "series_id": series_id,
            "period_label": fy,
            "ye_march": str(ye),
            "geo_code": geo_code,
            "geo_name": geo_name,
            "geo_type": geo_type,
            "value": str(int(round(value))),
            "unit": "recorded_offences",
            "source_id": "ho_prc_pfa",
        }

    crime_rows = []
    for fy, value in sorted(crime_totals.items()):
        rec = row("prc_crime_excl_fraud", fy, value)
        if rec:
            crime_rows.append(rec)
    for (fy, group_name), value in sorted(group_totals.items()):
        series_id = PRC_GROUP_IDS.get(group_name)
        if not series_id:
            continue
        rec = row(series_id, fy, value)
        if rec:
            crime_rows.append(rec)
    for fy, value in sorted(rape_totals.items()):
        rec = row("prc_rape_adult", fy, value)
        if rec:
            crime_rows.append(rec)
    _write_csv(CANONICAL / "prc_crime_ew.csv", crime_rows)

    csa_rows = []
    for (fy, group), value in sorted(csa_totals.items()):
        rec = row(f"prc_csa_{group}", fy, value)
        if rec:
            csa_rows.append(rec)
    _write_csv(CANONICAL / "prc_csa_ew.csv", csa_rows)

    pfa_crime = []
    for (fy, force), value in sorted(force_crime.items()):
        rec = row("prc_crime_excl_fraud", fy, value, geo_name=force, geo_code="", geo_type="pfa")
        if rec:
            pfa_crime.append(rec)
    _write_csv(CANONICAL / "prc_crime_pfa.csv", pfa_crime)

    pfa_csa = []
    for (fy, force), value in sorted(force_csa.items()):
        rec = row("prc_csa_contact", fy, value, geo_name=force, geo_code="", geo_type="pfa")
        if rec:
            pfa_csa.append(rec)
    _write_csv(CANONICAL / "prc_csa_pfa.csv", pfa_csa)
    return crime_rows + csa_rows


CSP_LATEST_SHEET = "2025_26"


def extract_prc_csp(path: Path | None = None) -> list[dict]:
    """Latest-year CSP counts. The ODS uncompressed XML is huge; skip older sheets."""
    path = path or RAW / "prc-csp-mar2021-mar2026.ods"
    out_crime = CANONICAL / "prc_crime_csp.csv"
    out_csa = CANONICAL / "prc_csa_csp.csv"
    if (
        out_crime.exists()
        and out_csa.exists()
        and out_crime.stat().st_mtime >= path.stat().st_mtime
    ):
        return []
    codes = offence_code_sets()
    contact = codes["identifiable_contact"]
    crime: dict[tuple[str, str, str], float] = defaultdict(float)
    csa: dict[tuple[str, str, str], float] = defaultdict(float)
    year_quarters: dict[str, set[str]] = defaultdict(set)
    header = None
    for _sheet, row_i, cells in iter_ods_sheet_rows(
        path, {CSP_LATEST_SHEET}, stop_after=CSP_LATEST_SHEET
    ):
        if header is None:
            if "CSP Name" in cells or "Offence Code" in cells:
                header = {name: idx for idx, name in enumerate(cells) if name}
            continue
        if not header:
            continue
        try:
            csp = (cells[header["CSP Name"]] or "").strip()
            code = cells[header["Offence Code"]]
            count_key = header.get("Offence Count") if "Offence Count" in header else header.get("Number of Offences")
            raw_n = cells[count_key]
            fy = cells[header["Financial Year"]]
            offence_group = cells[header["Offence Group"]]
            csp_code = (cells[header["CSP Code"]] or "").strip() if "CSP Code" in header else ""
            quarter_idx = header.get("Financial Quarter")
            quarter = (cells[quarter_idx] or "").strip() if quarter_idx is not None and quarter_idx < len(cells) else ""
        except (KeyError, IndexError, TypeError):
            continue
        if not csp or not _keep_force(csp):
            continue
        try:
            n = float(raw_n)
        except (TypeError, ValueError):
            continue
        ye = financial_year_to_ye_march(fy)
        if ye is None:
            continue
        if quarter:
            year_quarters[str(ye)].add(quarter)
        key = (str(ye), csp_code, csp)
        if offence_group != FRAUD_GROUP:
            crime[key] += n
        if code in contact:
            csa[key] += n

    def geo_rows(series_id: str, totals: dict[tuple[str, str, str], float]) -> list[dict]:
        rows = []
        for (ye, csp_code, csp), value in sorted(totals.items()):
            if year_quarters and len(year_quarters.get(ye, ())) < 4:
                continue
            rows.append(
                {
                    "series_id": series_id,
                    "period_label": f"YE Mar {ye}",
                    "ye_march": ye,
                    "geo_code": csp_code,
                    "geo_name": csp,
                    "geo_type": "csp",
                    "value": str(int(round(value))),
                    "unit": "recorded_offences",
                    "source_id": "ho_prc_csp",
                }
            )
        return rows

    crime_rows = geo_rows("prc_crime_excl_fraud", crime)
    csa_rows = geo_rows("prc_csa_contact", csa)
    _write_csv(out_crime, crime_rows)
    _write_csv(out_csa, csa_rows)
    return crime_rows + csa_rows


def extract_ltim_ye_march(path: Path | None = None) -> list[dict]:
    path = path or RAW / "ons-ltim.xlsx"
    sheet_rows = read_xlsx_sheet(path, "1")
    out = []
    for row in sheet_rows:
        flow = re.sub(r"\s+", " ", (row.get("A") or "").replace("\n", " ")).strip().lower()
        period = (row.get("B") or "").replace("\n", " ")
        all_nats = row.get("C")
        parsed = parse_ye_period(period)
        if flow.startswith("immigration"):
            key = "ltim_immigration"
        elif flow.startswith("emigration"):
            key = "ltim_emigration"
        elif flow.startswith("net"):
            key = "ltim_net"
        else:
            key = None
        if not parsed or parsed[0] != "Mar" or not key:
            continue
        _, year = parsed
        try:
            value = int(float(all_nats))
        except (TypeError, ValueError):
            continue
        out.append(
            {
                "series_id": key,
                "period_label": f"YE Mar {year}",
                "ye_march": str(year),
                "geo_code": "K02000001",
                "geo_name": "United Kingdom",
                "geo_type": "country",
                "value": str(value),
                "unit": "people",
                "source_id": "ons_ltim",
            }
        )
    _write_csv(CANONICAL / "ltim_uk_ye_march.csv", out)
    return out


MAR31 = re.compile(r"^31 Mar (\d{4})$")


def _sheet_rows(path: Path, sheet: str) -> list[list[str]]:
    return [cells for name, _, cells in iter_ods_sheet_rows(path, {sheet})]


def _march_header(rows: list[list[str]]) -> tuple[list[str], int] | None:
    for i, cells in enumerate(rows):
        if any(MAR31.match((c or "").strip()) for c in cells):
            return cells, i
    return None


def _match_row(rows: list[list[str]], after: int, required: tuple[str, ...]) -> list[str] | None:
    need = tuple(part.lower() for part in required)
    for cells in rows[after + 1 :]:
        prefix = tuple((cells[i] if i < len(cells) else "").strip().lower() for i in range(len(need)))
        if prefix == need:
            return cells
    return None


def _march_values(header: list[str], row: list[str]) -> dict[str, float]:
    out: dict[str, float] = {}
    for i, label in enumerate(header):
        match = MAR31.match((label or "").strip())
        if not match or i >= len(row):
            continue
        try:
            out[match.group(1)] = float(row[i])
        except (TypeError, ValueError):
            continue
    return out


def _prison_rows(series_id: str, values: dict[str, float], source_id: str) -> list[dict]:
    rows = []
    for year, value in sorted(values.items(), key=lambda item: int(item[0])):
        rows.append(
            {
                "series_id": series_id,
                "period_label": f"31 Mar {year}",
                "ye_march": year,
                "geo_code": "E92000001+W92000004",
                "geo_name": "England and Wales",
                "geo_type": "country_pair",
                "value": str(int(round(value))),
                "unit": "prisoners",
                "source_id": source_id,
            }
        )
    return rows


def extract_prison() -> list[dict]:
    annual = RAW / "prison-population-2026.ods"
    latest = RAW / "prison-population-31-Mar-2026.ods"
    specs = [
        {
            "series_id": "oms_prison_total",
            "annual_sheet": "Table_1_A_1",
            "annual_match": ("Male and female", "All ages", "All custody types"),
            "latest_sheet": "Table_1_Q_1",
            "latest_match": ("Male and female", "All ages", "All custody types"),
        },
        {
            "series_id": "oms_prison_sexual_sentenced",
            "annual_sheet": "Table_1_A_6",
            "annual_match": ("Male and female", "All ages", "Sexual offences"),
            "latest_sheet": "Table_1_Q_5",
            "latest_match": ("Male and female", "All ages", "Sexual offences"),
        },
        {
            "series_id": "oms_prison_foreign",
            "annual_sheet": "Table_1_A_24",
            "annual_match": ("Foreign nationals", "All custody types"),
            "latest_sheet": "Table_1_Q_9",
            "latest_match": ("Foreign nationals", "All custody types"),
        },
    ]
    all_rows: list[dict] = []
    for spec in specs:
        values: dict[str, float] = {}
        source_id = "moj_oms_annual"
        if annual.exists():
            rows = _sheet_rows(annual, spec["annual_sheet"])
            found = _march_header(rows)
            if found:
                header, idx = found
                row = _match_row(rows, idx, spec["annual_match"])
                if row:
                    values.update(_march_values(header, row))
        if latest.exists():
            rows = _sheet_rows(latest, spec["latest_sheet"])
            found = _march_header(rows)
            if found:
                header, idx = found
                row = _match_row(rows, idx, spec["latest_match"])
                if row:
                    extra = _march_values(header, row)
                    values.update(extra)
                    if extra:
                        source_id = "moj_oms_annual"
        if not values:
            continue
        all_rows.extend(_prison_rows(spec["series_id"], values, source_id))
    _write_csv(CANONICAL / "oms_prison_ew.csv", all_rows)
    return all_rows


CSEW_SERIES = (
    (
        "csew_sexual_assault",
        "Any sexual assault (including attempts but excluding causing sexual activity",
    ),
    ("csew_rape", "Rape including attempts"),
)


def extract_csew(path: Path | None = None) -> list[dict]:
    path = path or RAW / "csew-sexual-ye-march-2025.xlsx"
    rows_sheet = read_xlsx_sheet(path, "Table 3")
    header = None
    series_rows: dict[str, dict] = {}
    for cells in rows_sheet:
        label = (cells.get("A") or "").replace("\n", " ").strip()
        if "Type of assault" in label:
            header = cells
            continue
        if not header:
            continue
        for series_id, prefix in CSEW_SERIES:
            if series_id not in series_rows and label.startswith(prefix):
                series_rows[series_id] = cells
                break
        if len(series_rows) == len(CSEW_SERIES):
            break
    missing = [sid for sid, _prefix in CSEW_SERIES if sid not in series_rows]
    if not header or missing:
        raise ValueError(f"CSEW Table 3 prevalence series not found: {missing or 'header'}")
    out = []
    for series_id, series_row in series_rows.items():
        for col, title in header.items():
            if col == "A":
                continue
            text = (title or "").replace("\n", " ")
            if "Oct" in text:
                continue
            match = MAR_PERIOD.search(text)
            if not match:
                continue
            year = match.group(1)
            value = _numeric(series_row.get(col) or "")
            if value is None:
                continue
            out.append(
                {
                    "series_id": series_id,
                    "period_label": f"YE Mar {year}",
                    "ye_march": year,
                    "geo_code": "E92000001+W92000004",
                    "geo_name": "England and Wales",
                    "geo_type": "country_pair",
                    "value": str(round(value, 2)),
                    "unit": "percent_of_adults_16_to_59",
                    "source_id": "csew_sexual",
                }
            )
    out.sort(key=lambda row: (row["series_id"], int(row["ye_march"])))
    _write_csv(CANONICAL / "csew_sexual_ew.csv", out)
    return out


def extract_visas(path: Path | None = None) -> list[dict]:
    path = path or RAW / "entry-clearance-visa-outcomes-mar-2026.xlsx"
    by_year: dict[int, dict[str, float]] = {}
    quarters: dict[int, set[str]] = {}
    for rec in iter_xlsx_records(path, "Data_Vis_D02"):
        if rec.get("Case outcome") != "Issued":
            continue
        quarter = rec.get("Quarter") or ""
        ye = quarter_to_ye_march(quarter)
        if ye is None:
            continue
        value = _numeric(rec.get("Decisions") or "")
        if value is None:
            continue
        group = rec.get("Visa type group") or ""
        subgroup = rec.get("Visa type subgroup") or ""
        if group == "Visitor" or subgroup == "Transit":
            continue
        slot = by_year.setdefault(ye, {"non_visit": 0.0, "work": 0.0, "study": 0.0, "family": 0.0})
        slot["non_visit"] += value
        key = group.lower()
        if key in slot:
            slot[key] += value
        quarters.setdefault(ye, set()).add(quarter)
    series_map = {
        "non_visit": "ho_visas_non_visit",
        "work": "ho_visas_work",
        "study": "ho_visas_study",
        "family": "ho_visas_family",
    }
    out = []
    for year in sorted(by_year):
        if len(quarters[year]) < 4:
            continue
        for key, series_id in series_map.items():
            out.append(
                {
                    "series_id": series_id,
                    "period_label": f"YE Mar {year}",
                    "ye_march": str(year),
                    "geo_code": "K02000001",
                    "geo_name": "United Kingdom",
                    "geo_type": "country",
                    "value": str(int(round(by_year[year][key]))),
                    "unit": "entry_clearance_grants",
                    "source_id": "ho_immigration_system",
                }
            )
    _write_csv(CANONICAL / "ho_visas_uk_ye_march.csv", out)
    return out


HOTEL_ACCOMMODATION = "Contingency Accommodation - Hotel"
DISPERSAL_ACCOMMODATION = "Dispersal Accommodation"
SUBSISTENCE_ONLY = "Subsistence Only"
# Current GOV.UK cash rates — a policy snapshot, not a 31 March statistical series.
ASYLUM_SUPPORT_RATES = {
    "as_at": "August 2026",
    "self_catered_gbp_pw": 49.18,
    "meals_provided_gbp_pw": 9.95,
    "source": "https://www.gov.uk/asylum-support/what-youll-get",
    "utilities_source": "https://www.gov.uk/government/publications/assessing-destitution-instruction/assessing-destitution-accessible",
}
HO_OUTTURN_COLS = {"B": 2022, "C": 2023, "D": 2024, "E": 2025, "F": 2026}
HO_RESOURCE_LINES = {
    "Asylum Support, Resettlement and Accommodation": "ho_asra_spend",
    "Asylum & Protection": "ho_asylum_protection_spend",
    "Immigration Enforcement": "ho_enforcement_spend",
    "Border Force": "ho_border_force_spend",
    "Total Resource DEL": "ho_resource_del",
}
UC_STATUS_IDS = {
    "CTA - UK, Ireland, Right of Abode": "uc_cta",
    "EU Settlement Scheme": "uc_euss",
    "Humanitarian": "uc_humanitarian",
    "Refugee": "uc_refugee",
    "Indefinite Leave to Remain (not EU Settlement Scheme)": "uc_ilr",
    "Limited Leave to Remain (not EU Settlement Scheme) including Family Reunion": "uc_limited",
    "Other": "uc_other",
    "No immigration status recorded on digital systems": "uc_no_status",
}
UC_NOT_CTA = ("uc_euss", "uc_humanitarian", "uc_refugee", "uc_ilr", "uc_limited", "uc_other")
UC_RECORDED = ("uc_cta",) + UC_NOT_CTA


def _uc_status(cells: list[str]) -> str:
    """Immigration-status label. August 2026 tables put it in column 0; earlier files used column 1."""
    for index in (0, 1):
        text = ((cells[index] if index < len(cells) else "") or "").strip()
        if text in UC_STATUS_IDS:
            return text
    return ""
DWP_SPEND_IDS = {
    "Total benefit expenditure": "dwp_total_spend",
    "Universal Credit": "dwp_uc_spend",
    "State Pension": "dwp_pension_spend",
    "Personal Independence Payment": "dwp_pip_spend",
    "Housing benefits (exc. Universal Credit)": "dwp_hb_spend",
}
FEB = re.compile(r"^Feb-(\d{2})$")
JAN = re.compile(r"^Jan-(\d{2})$")
MAR_DATE = re.compile(r"^31 Mar (\d{4})$")


def extract_asylum_support(path: Path | None = None) -> list[dict]:
    path = path or RAW / "asylum-support-mar-2026.xlsx"
    totals: dict[int, float] = {}
    by_acc: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    rows = read_xlsx_sheet(path, "Data_Asy_D09")
    for row in rows[2:]:
        match = MAR_DATE.match(str(row.get("A") or "").strip())
        if not match:
            continue
        year = int(match.group(1))
        value = _numeric(str(row.get("G") or ""))
        if value is None:
            continue
        acc = (row.get("E") or "").strip()
        totals[year] = totals.get(year, 0.0) + value
        if acc:
            by_acc[year][acc] += value
    out = []

    def add(series_id: str, year: int, value: float) -> None:
        out.append(
            {
                "series_id": series_id,
                "period_label": f"31 Mar {year}",
                "ye_march": str(year),
                "geo_code": "K02000001",
                "geo_name": "United Kingdom",
                "geo_type": "country",
                "value": str(int(round(value))),
                "unit": "people",
                "source_id": "ho_asylum",
            }
        )

    for year in sorted(totals):
        total = totals[year]
        subsistence = by_acc[year].get(SUBSISTENCE_ONLY, 0.0)
        add("ho_asylum_supported", year, total)
        add("ho_asylum_housed", year, total - subsistence)
        add("ho_asylum_dispersal", year, by_acc[year].get(DISPERSAL_ACCOMMODATION, 0.0))
        if subsistence:
            add("ho_asylum_subsistence", year, subsistence)
        hotels = by_acc[year].get(HOTEL_ACCOMMODATION, 0.0)
        if hotels:
            add("ho_asylum_hotels", year, hotels)
    _write_csv(CANONICAL / "ho_asylum_support_ye_march.csv", out)
    latest_year = max(totals)
    subsistence = by_acc[latest_year].get(SUBSISTENCE_ONLY, 0.0)
    dump_json(
        CANONICAL / "ho_asylum_support_package.json",
        {
            "year": str(latest_year),
            "period_label": f"31 Mar {latest_year}",
            "supported": int(round(totals[latest_year])),
            "housed": int(round(totals[latest_year] - subsistence)),
            "dispersal": int(round(by_acc[latest_year].get(DISPERSAL_ACCOMMODATION, 0.0))),
            "hotels": int(round(by_acc[latest_year].get(HOTEL_ACCOMMODATION, 0.0))),
            "subsistence": int(round(subsistence)),
            "rates": ASYLUM_SUPPORT_RATES,
            "note": (
                "People in Home Office housing at 31 March. Dispersal is contracted housing; "
                "hotels are contingency accommodation from 2023. Subsistence-only is a cash "
                "allowance without a Home Office house — not a free-utilities package. "
                "Weekly cash rates are the current GOV.UK published allowance, not a 31 March "
                "observation, and not Universal Credit. Gas, electricity and water in provided "
                "housing sit inside the accommodation contract, not a separate statistical line."
            ),
        },
    )
    return out


def extract_asylum_la(path: Path | None = None) -> list[dict]:
    path = path or RAW / "support-local-authority-datasets-mar-2026.xlsx"
    totals: dict[tuple[int, str, str], float] = defaultdict(float)
    hotels: dict[tuple[int, str, str], float] = defaultdict(float)
    rows = read_xlsx_sheet(path, "Data_Asy_D11")
    for row in rows[2:]:
        match = MAR_DATE.match(str(row.get("A") or "").strip())
        if not match:
            continue
        code = (row.get("E") or "").strip()
        name = (row.get("D") or "").strip()
        if not code.startswith(("E", "W")):
            continue
        value = _numeric(str(row.get("G") or ""))
        if value is None:
            continue
        year = int(match.group(1))
        key = (year, code, name)
        totals[key] += value
        if (row.get("F") or "").strip() == HOTEL_ACCOMMODATION:
            hotels[key] += value
    out = []
    for (year, code, name), value in sorted(totals.items()):
        out.append(
            {
                "series_id": "ho_asylum_supported",
                "period_label": f"31 Mar {year}",
                "ye_march": str(year),
                "geo_code": code,
                "geo_name": name,
                "geo_type": "lad",
                "value": str(int(round(value))),
                "unit": "people",
                "source_id": "ho_asylum_la",
            }
        )
    for (year, code, name), value in sorted(hotels.items()):
        out.append(
            {
                "series_id": "ho_asylum_hotels",
                "period_label": f"31 Mar {year}",
                "ye_march": str(year),
                "geo_code": code,
                "geo_name": name,
                "geo_type": "lad",
                "value": str(int(round(value))),
                "unit": "people",
                "source_id": "ho_asylum_la",
            }
        )
    _write_csv(CANONICAL / "ho_asylum_support_lad.csv", out)
    return out


def extract_ho_spend(path: Path | None = None) -> list[dict]:
    path = path or RAW / "ho-core-data-2026.xlsx"
    rows = read_xlsx_sheet(path, "Total_departmental_spending")
    in_resource = False
    found: dict[str, dict[int, float]] = {sid: {} for sid in HO_RESOURCE_LINES.values()}
    for row in rows:
        name = (row.get("A") or "").strip()
        if name == "Resource DEL":
            in_resource = True
            continue
        if not in_resource:
            continue
        series_id = HO_RESOURCE_LINES.get(name)
        if series_id:
            for col, year in HO_OUTTURN_COLS.items():
                value = _numeric(str(row.get(col) or ""))
                if value is None or value == 0:
                    continue
                found[series_id][year] = value / 1000.0
        if name == "Total Resource DEL":
            break
    out = []
    for series_id, by_year in found.items():
        for year in sorted(by_year):
            out.append(
                {
                    "series_id": series_id,
                    "period_label": f"YE Mar {year}",
                    "ye_march": str(year),
                    "geo_code": "K02000001",
                    "geo_name": "United Kingdom",
                    "geo_type": "country",
                    "value": str(round(by_year[year], 1)),
                    "unit": "gbp_million",
                    "source_id": "ho_ara_core",
                }
            )
    _write_csv(CANONICAL / "ho_resource_del_ye_march.csv", out)
    return out


def extract_uc_immigration(path: Path | None = None) -> list[dict]:
    path = path or RAW / "uc-immigration-to-august-2026.ods"
    header = None
    by_series: dict[str, dict[int, float]] = defaultdict(dict)
    for sheet, row_i, cells in iter_ods_sheet_rows(path):
        if sheet != "Table_1":
            continue
        if row_i == 7:
            header = cells
            continue
        if header is None or row_i < 9:
            continue
        status = _uc_status(cells)
        series_id = UC_STATUS_IDS.get(status)
        if not series_id:
            continue
        for i, label in enumerate(header):
            match = FEB.match(str(label or "").strip())
            if not match or i >= len(cells):
                continue
            value = _numeric(str(cells[i] or ""))
            if value is None:
                continue
            year = 2000 + int(match.group(1))
            by_series[series_id][year] = value
    years = sorted({year for series in by_series.values() for year in series})
    for year in years:
        not_cta = sum(by_series.get(sid, {}).get(year, 0.0) for sid in UC_NOT_CTA)
        recorded = sum(by_series.get(sid, {}).get(year, 0.0) for sid in UC_RECORDED)
        if not_cta:
            by_series["uc_not_cta"][year] = not_cta
        if recorded:
            cta = by_series.get("uc_cta", {}).get(year, 0.0)
            by_series["uc_cta_share"][year] = round(100.0 * cta / recorded, 1)
            by_series["uc_not_cta_share"][year] = round(100.0 * not_cta / recorded, 1)
    out = []
    share_ids = {"uc_cta_share", "uc_not_cta_share"}
    for series_id, by_year in by_series.items():
        unit = "percent" if series_id in share_ids else "people"
        for year in sorted(by_year):
            value = by_year[year]
            out.append(
                {
                    "series_id": series_id,
                    "period_label": f"Feb {year}",
                    "ye_march": str(year),
                    "geo_code": "K03000001",
                    "geo_name": "Great Britain",
                    "geo_type": "country",
                    "value": str(value if unit == "percent" else int(round(value))),
                    "unit": unit,
                    "source_id": "dwp_uc_immigration",
                }
            )
    out.sort(key=lambda row: (row["series_id"], int(row["ye_march"])))
    _write_csv(CANONICAL / "uc_immigration_gb_ye_march.csv", out)
    snapshot = extract_uc_employment(path)
    if snapshot:
        dump_json(CANONICAL / "uc_employment_snapshot.json", snapshot)
    return out


def extract_uc_employment(path: Path | None = None) -> dict | None:
    path = path or RAW / "uc-immigration-to-august-2026.ods"
    header = None
    year = None
    month_start = None
    groups: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    current = None
    for sheet, row_i, cells in iter_ods_sheet_rows(path):
        if sheet != "Table_2":
            continue
        if row_i == 7:
            for i, cell in enumerate(cells):
                match = JAN.match(str(cell or "").strip())
                if match:
                    year = 2000 + int(match.group(1))
                    month_start = i
                    break
            continue
        if row_i == 9:
            header = cells
            continue
        if header is None or month_start is None or row_i < 11:
            continue
        status = _uc_status(cells)
        if status:
            current = status
        if not current:
            continue
        for offset, key in enumerate(("out", "paye", "self", "both")):
            i = month_start + offset
            if i >= len(cells):
                continue
            value = _numeric(str(cells[i] or ""))
            if value is None:
                continue
            groups[current][key] += value
    if year is None or not groups:
        return None

    def pack(status_names: tuple[str, ...]) -> dict:
        bucket = {"out": 0.0, "paye": 0.0, "self": 0.0, "both": 0.0}
        for name in status_names:
            for key, value in groups.get(name, {}).items():
                bucket[key] += value
        in_work = bucket["paye"] + bucket["self"] + bucket["both"]
        total = bucket["out"] + in_work
        return {
            "out_of_work": int(round(bucket["out"])),
            "in_work": int(round(in_work)),
            "paye_only": int(round(bucket["paye"])),
            "self_employed": int(round(bucket["self"] + bucket["both"])),
            "total": int(round(total)),
            "in_work_share": round(100.0 * in_work / total, 1) if total else None,
        }

    not_cta_names = tuple(name for name, sid in UC_STATUS_IDS.items() if sid in UC_NOT_CTA)
    return {
        "period_label": f"Jan {year}",
        "ye_march": str(year),
        "geo_name": "Great Britain",
        "note": "Employment is published with a one-month lag, so January is lined up with February caseload and year ending March. In work is PAYE, self-employment, or both. Not people here illegally.",
        "cta": pack(("CTA - UK, Ireland, Right of Abode",)),
        "not_cta": pack(not_cta_names),
        "refugee": pack(("Refugee",)),
        "euss": pack(("EU Settlement Scheme",)),
    }


def _align_ods_year_values(header: list, cells: list, start: int = 3) -> list[str]:
    year_n = max(len(header) - start, 0)
    values = list(cells[start:])
    while values and not str(values[-1]).strip():
        values.pop()
    if len(values) < year_n:
        values = [""] * (year_n - len(values)) + values
    elif len(values) > year_n:
        values = values[-year_n:]
    return values


def extract_dwp_expenditure(path: Path | None = None) -> list[dict]:
    path = path or RAW / "dwp-benefit-expenditure-autumn-2026.ods"
    header_years = None
    header_kind = None
    found: dict[str, dict[int, float]] = {sid: {} for sid in DWP_SPEND_IDS.values()}
    for sheet, row_i, cells in iter_ods_sheet_rows(path):
        if sheet != "Table_1a":
            continue
        if row_i == 1:
            header_years = cells
            continue
        if row_i == 2:
            header_kind = cells
            continue
        if header_years is None or header_kind is None or row_i < 4:
            continue
        name = ((cells[1] if len(cells) > 1 else "") or "").strip()
        series_id = DWP_SPEND_IDS.get(name)
        if not series_id:
            continue
        values = _align_ods_year_values(header_years, cells)
        year_labels = header_years[3 : 3 + len(values)]
        kinds = header_kind[3 : 3 + len(values)]
        for label, kind, raw in zip(year_labels, kinds, values):
            if str(kind or "").strip() != "Outturn":
                continue
            year = financial_year_to_ye_march(str(label or "").strip())
            value = _numeric(str(raw or ""))
            if year is None or value is None:
                continue
            found[series_id][year] = value
    out = []
    for series_id, by_year in found.items():
        for year in sorted(by_year):
            out.append(
                {
                    "series_id": series_id,
                    "period_label": f"YE Mar {year}",
                    "ye_march": str(year),
                    "geo_code": "K03000001",
                    "geo_name": "Great Britain",
                    "geo_type": "country",
                    "value": str(round(by_year[year], 1)),
                    "unit": "gbp_million",
                    "source_id": "dwp_benefit_expenditure",
                }
            )
    _write_csv(CANONICAL / "dwp_benefit_expenditure_ye_march.csv", out)
    return out


def extract_illegal_entry(path: Path | None = None) -> list[dict]:
    path = path or RAW / "illegal-entry-routes-dataset-mar-2026.xlsx"
    by_year: dict[int, float] = {}
    quarters: dict[int, set[str]] = {}
    for rec in iter_xlsx_records(path, "Data_IER_D01"):
        quarter = rec.get("Quarter") or ""
        ye = quarter_to_ye_march(quarter)
        if ye is None:
            continue
        value = _numeric(rec.get("Number of detections") or "")
        if value is None:
            continue
        by_year[ye] = by_year.get(ye, 0.0) + value
        quarters.setdefault(ye, set()).add(quarter)
    out = []
    for year in sorted(by_year):
        if len(quarters[year]) < 4:
            continue
        out.append(
            {
                "series_id": "ho_illegal_entry",
                "period_label": f"YE Mar {year}",
                "ye_march": str(year),
                "geo_code": "K02000001",
                "geo_name": "United Kingdom",
                "geo_type": "country",
                "value": str(int(round(by_year[year]))),
                "unit": "detected_arrivals",
                "source_id": "ho_illegal_entry",
            }
        )
    _write_csv(CANONICAL / "ho_illegal_entry_uk_ye_march.csv", out)
    return out


def extract_returns_detention(
    returns_path: Path | None = None, detention_path: Path | None = None
) -> list[dict]:
    returns_path = returns_path or RAW / "ho-returns-datasets-mar-2026.xlsx"
    detention_path = detention_path or RAW / "ho-detention-datasets-mar-2026.xlsx"
    returns: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    return_quarters: dict[int, set[str]] = defaultdict(set)
    for rec in iter_xlsx_records(returns_path, "Data_Ret_D01"):
        ye = quarter_to_ye_march(rec.get("Quarter") or "")
        value = _numeric(rec.get("Number of returns") or "")
        if ye is None or value is None:
            continue
        group = (rec.get("Return type group") or "").strip()
        if group == "Enforced return":
            key = "enforced"
        elif group == "Voluntary return":
            key = "voluntary"
        elif group.startswith("Refused entry"):
            key = "port"
        else:
            continue
        returns[ye][key] += value
        return_quarters[ye].add(rec.get("Quarter") or "")
    stock: dict[int, float] = defaultdict(float)
    entering: dict[int, float] = defaultdict(float)
    enter_quarters: dict[int, set[str]] = defaultdict(set)
    for rec in iter_xlsx_records(detention_path, "Data_Det_D02"):
        day = None
        for key, raw in rec.items():
            if str(key).lower().startswith("date"):
                day = _excel_date(raw)
                break
        if day is None or day.month != 3 or day.day != 31:
            continue
        value = _numeric(rec.get("People") or "")
        if value is not None:
            stock[day.year] += value
    for rec in iter_xlsx_records(detention_path, "Data_Det_D01"):
        ye = quarter_to_ye_march(rec.get("Quarter") or "")
        value = _numeric(rec.get("Entering") or "")
        if ye is None or value is None:
            continue
        entering[ye] += value
        enter_quarters[ye].add(rec.get("Quarter") or "")
    out: list[dict] = []

    def add(series_id: str, year: int, value: float, unit: str, source_id: str, period: str) -> None:
        out.append(
            {
                "series_id": series_id,
                "period_label": period,
                "ye_march": str(year),
                "geo_code": "K02000001",
                "geo_name": "United Kingdom",
                "geo_type": "country",
                "value": str(int(round(value))),
                "unit": unit,
                "source_id": source_id,
            }
        )

    for year in sorted(returns):
        if len(return_quarters[year]) < 4:
            continue
        enforced = returns[year].get("enforced", 0.0)
        voluntary = returns[year].get("voluntary", 0.0)
        period = f"YE Mar {year}"
        add("ho_returns_enforced", year, enforced, "returns", "ho_returns", period)
        add("ho_returns_voluntary", year, voluntary, "returns", "ho_returns", period)
        add("ho_returns_total", year, enforced + voluntary, "returns", "ho_returns", period)
        port = returns[year].get("port")
        if port:
            add("ho_port_refusals", year, port, "port_refusals", "ho_returns", period)
    for year in sorted(stock):
        add("ho_detention_stock", year, stock[year], "people", "ho_detention", f"31 Mar {year}")
    for year in sorted(entering):
        if len(enter_quarters[year]) < 4:
            continue
        add(
            "ho_detention_entering",
            year,
            entering[year],
            "people_entering",
            "ho_detention",
            f"YE Mar {year}",
        )
    fno: dict[int, float] = defaultdict(float)
    fno_quarters: dict[int, set[str]] = defaultdict(set)
    for rec in iter_xlsx_records(returns_path, "Data_Ret_D03"):
        ye = quarter_to_ye_march(rec.get("Quarter") or "")
        value = _numeric(rec.get("Number of foreign national offender returns") or "")
        if ye is None or value is None:
            continue
        fno[ye] += value
        fno_quarters[ye].add(rec.get("Quarter") or "")
    for year in sorted(fno):
        if len(fno_quarters[year]) < 4:
            continue
        add("ho_returns_fno", year, fno[year], "fno_returns", "ho_returns", f"YE Mar {year}")
    if not out:
        raise ValueError("No returns or detention rows parsed")
    _write_csv(CANONICAL / "ho_returns_detention_uk_ye_march.csv", out)
    return out


def extract_safe_legal(
    visas_path: Path | None = None,
    resettlement_path: Path | None = None,
    extensions_path: Path | None = None,
) -> list[dict]:
    visas_path = visas_path or RAW / "entry-clearance-visa-outcomes-mar-2026.xlsx"
    resettlement_path = resettlement_path or RAW / "ho-resettlement-datasets-mar-2026.xlsx"
    extensions_path = extensions_path or RAW / "ho-extensions-datasets-mar-2026.xlsx"
    out_parts: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    visa_quarters: dict[int, set[str]] = defaultdict(set)
    for rec in iter_xlsx_records(visas_path, "Data_Vis_D02"):
        if rec.get("Case outcome") != "Issued":
            continue
        ye = quarter_to_ye_march(rec.get("Quarter") or "")
        value = _numeric(rec.get("Decisions") or "")
        if ye is None or value is None:
            continue
        visa_type = rec.get("Visa type") or ""
        subgroup = rec.get("Visa type subgroup") or ""
        if visa_type == "Refugee Family Reunion" or subgroup == "Refugee Family Reunion":
            key = "reunion"
        elif visa_type == "Ukraine Visa Schemes" or "Ukraine" in subgroup:
            key = "ukraine"
        elif "BN(O)" in visa_type or "BN(O)" in subgroup:
            key = "bno"
        else:
            continue
        out_parts[ye][key] += value
        visa_quarters[ye].add(rec.get("Quarter") or "")
    for rec in iter_xlsx_records(resettlement_path, "Data_Res_D02"):
        ye = quarter_to_ye_march(rec.get("Quarter") or "")
        value = _numeric(rec.get("Persons") or "")
        if ye is None or value is None:
            continue
        out_parts[ye]["resettled"] += value
    ext_parts: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    ext_quarters: dict[int, set[str]] = defaultdict(set)
    for rec in iter_xlsx_records(extensions_path, "Data_Exe_D01"):
        if rec.get("Case outcome") != "Granted":
            continue
        ye = quarter_to_ye_march(rec.get("Quarter") or "")
        value = _numeric(rec.get("Decisions") or "")
        if ye is None or value is None:
            continue
        category = rec.get("Category of leave") or ""
        subgroup = rec.get("Category of leave subgroup") or ""
        if category == "BN(O) Route":
            key = "bno"
        elif category == "Ukraine Visa Schemes":
            key = "ukraine"
        else:
            continue
        ext_parts[ye][key] += value
        ext_quarters[ye].add(rec.get("Quarter") or "")
        if subgroup == "Ukraine Permission Extension Scheme":
            ext_parts[ye]["upe"] += value
    out: list[dict] = []

    def add(series_id: str, year: int, value: float, unit: str, source_id: str) -> None:
        out.append(
            {
                "series_id": series_id,
                "period_label": f"YE Mar {year}",
                "ye_march": str(year),
                "geo_code": "K02000001",
                "geo_name": "United Kingdom",
                "geo_type": "country",
                "value": str(int(round(value))),
                "unit": unit,
                "source_id": source_id,
            }
        )

    for year in sorted(out_parts):
        if len(visa_quarters[year]) < 4:
            continue
        slot = out_parts[year]
        reunion = slot.get("reunion", 0.0)
        ukraine = slot.get("ukraine", 0.0)
        bno = slot.get("bno", 0.0)
        resettled = slot.get("resettled", 0.0)
        add("ho_hum_reunion", year, reunion, "entry_clearance_grants", "ho_immigration_system")
        if resettled:
            add("ho_hum_resettled", year, resettled, "resettlement_arrivals", "ho_resettlement")
        if ukraine:
            add("ho_hum_ukraine_out", year, ukraine, "entry_clearance_grants", "ho_immigration_system")
        if bno:
            add("ho_hum_bno_out", year, bno, "entry_clearance_grants", "ho_immigration_system")
        add(
            "ho_hum_out_of_country",
            year,
            reunion + ukraine + bno + resettled,
            "people_coming",
            "ho_safe_legal_routes",
        )
    for year in sorted(ext_parts):
        if len(ext_quarters[year]) < 4:
            continue
        slot = ext_parts[year]
        ukraine = slot.get("ukraine", 0.0)
        bno = slot.get("bno", 0.0)
        add("ho_hum_extensions", year, ukraine + bno, "in_country_grants", "ho_extensions")
        if ukraine:
            add("ho_hum_ukraine_ext", year, ukraine, "in_country_grants", "ho_extensions")
        if bno:
            add("ho_hum_bno_ext", year, bno, "in_country_grants", "ho_extensions")
        upe = slot.get("upe", 0.0)
        if upe:
            add("ho_hum_upe", year, upe, "in_country_grants", "ho_extensions")
    if not out:
        raise ValueError("No safe and legal route rows parsed")
    _write_csv(CANONICAL / "ho_safe_legal_uk_ye_march.csv", out)
    return out


MAR_DAY = re.compile(r"^01/03/(\d{4})$")
AWE_MAR = re.compile(r"^(\d{4}) MAR$")
AWE_REAL = "AWE: Whole Economy Real Terms Level (£): Seasonally Adjusted Regular Pay"
AWE_NOMINAL = "AWE: Whole Economy Level (£): Seasonally Adjusted Regular Pay Excluding Arrears"


def extract_hmrc_paye(path: Path | None = None) -> list[dict]:
    path = path or RAW / "hmrc-paye-nationality.ods"
    by_year: dict[int, dict[str, tuple[float, float]]] = {}
    for _sheet, row_i, cells in iter_ods_sheet_rows(path):
        if row_i == 0:
            continue
        date, nationality, employments, pay = (cells + ["", "", "", ""])[:4]
        match = MAR_DAY.match(str(date or "").strip())
        if not match or nationality not in {"UK", "EU", "Non-EU"}:
            continue
        emp = _numeric(str(employments or ""))
        median = _numeric(str(pay or ""))
        if emp is None or median is None:
            continue
        by_year.setdefault(int(match.group(1)), {})[nationality] = (emp, median)
    out = []
    for year in sorted(by_year):
        slot = by_year[year]
        if not {"UK", "EU", "Non-EU"} <= set(slot):
            continue
        uk, eu, noneu = slot["UK"][0], slot["EU"][0], slot["Non-EU"][0]
        nonuk = eu + noneu
        total = uk + nonuk
        rows = [
            ("hmrc_paye_uk", uk, "payrolled_employments"),
            ("hmrc_paye_eu", eu, "payrolled_employments"),
            ("hmrc_paye_noneu", noneu, "payrolled_employments"),
            ("hmrc_paye_nonuk", nonuk, "payrolled_employments"),
            ("hmrc_paye_nonuk_share", round(100.0 * nonuk / total, 1), "percent"),
            ("hmrc_median_uk", slot["UK"][1], "gbp_month"),
            ("hmrc_median_eu", slot["EU"][1], "gbp_month"),
            ("hmrc_median_noneu", slot["Non-EU"][1], "gbp_month"),
        ]
        for series_id, value, unit in rows:
            out.append(
                {
                    "series_id": series_id,
                    "period_label": f"Mar {year}",
                    "ye_march": str(year),
                    "geo_code": "K02000001",
                    "geo_name": "United Kingdom",
                    "geo_type": "country",
                    "value": str(value if unit != "payrolled_employments" else int(round(value))),
                    "unit": unit,
                    "source_id": "hmrc_paye_nationality",
                }
            )
    _write_csv(CANONICAL / "hmrc_paye_uk_ye_march.csv", out)
    return out


def extract_awe(path: Path | None = None) -> list[dict]:
    path = path or RAW / "ons-awe.csv"
    out = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            match = AWE_MAR.match((row.get("Title") or "").strip())
            if not match:
                continue
            year = int(match.group(1))
            real = _numeric(row.get(AWE_REAL) or "")
            nominal = _numeric(row.get(AWE_NOMINAL) or "")
            if real is not None:
                out.append(
                    {
                        "series_id": "awe_real_regular",
                        "period_label": f"Mar {year}",
                        "ye_march": str(year),
                        "geo_code": "K03000001",
                        "geo_name": "Great Britain",
                        "geo_type": "country",
                        "value": str(real),
                        "unit": "gbp_week",
                        "source_id": "ons_awe",
                    }
                )
            if nominal is not None:
                out.append(
                    {
                        "series_id": "awe_nominal_regular",
                        "period_label": f"Mar {year}",
                        "ye_march": str(year),
                        "geo_code": "K03000001",
                        "geo_name": "Great Britain",
                        "geo_type": "country",
                        "value": str(nominal),
                        "unit": "gbp_week",
                        "source_id": "ons_awe",
                    }
                )
    _write_csv(CANONICAL / "ons_awe_ye_march.csv", out)
    return out


DFE_AY = re.compile(r"^(\d{4})(\d{2})$")
CLS_YEAR = re.compile(r"^(\d{2})/(\d{2})\s+Percentage")
EAL_LANG = "Known or believed to be other than English"
ENG_LANG = "Known or believed to be English"
KS4_TOTAL_DIMS = (
    "sex",
    "ethnicity_major",
    "fsm_status",
    "sen_provision",
    "sen_status",
    "disadvantage_status",
    "prior_attainment",
    "school_admission_type",
)


def dfe_ay_to_ye_march(time_period: str) -> int | None:
    text = str(time_period).strip().replace("/", "")
    match = DFE_AY.match(text)
    if not match:
        return None
    start = int(match.group(1))
    end = int(match.group(2))
    end += 2000 if end < 100 else 0
    if end != start + 1:
        return None
    return end


def extract_dfe_pupils(path: Path | None = None) -> list[dict]:
    path = path or RAW / "dfe-pupils-2025-26.zip"
    by_series: dict[str, dict[int, float]] = defaultdict(dict)
    with zipfile.ZipFile(path) as zf:
        with zf.open("data/spc_pupils_ethnicity_and_language.csv") as handle:
            reader = csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8-sig", newline=""))
            for row in reader:
                if row.get("geographic_level") != "National":
                    continue
                if row.get("phase_type_grouping") != "Total":
                    continue
                if row.get("ethnicity_minor") != "Total":
                    continue
                year = dfe_ay_to_ye_march(row.get("time_period") or "")
                if year is None or year < 2018:
                    continue
                lang = (row.get("language") or "").strip()
                head = _numeric(row.get("headcount") or "")
                share = _numeric(row.get("percent_of_pupils") or "")
                if lang == EAL_LANG and head is not None:
                    by_series["dfe_eal_headcount"][year] = head
                    if share is not None:
                        by_series["dfe_eal_share"][year] = round(share, 1)
                elif lang == ENG_LANG and head is not None:
                    by_series["dfe_english_headcount"][year] = head
                elif lang == "Total" and head is not None:
                    by_series["dfe_pupils_total"][year] = head
    national = _write_dfe_rows(
        CANONICAL / "dfe_pupils_england_ye_march.csv",
        by_series,
        source_id="dfe_pupils",
        period="Jan {year}",
        units={
            "dfe_eal_share": "percent",
            "dfe_eal_headcount": "people",
            "dfe_english_headcount": "people",
            "dfe_pupils_total": "people",
        },
    )
    extract_dfe_pupils_lad(path)
    return national


def extract_dfe_pupils_lad(path: Path | None = None) -> list[dict]:
    path = path or RAW / "dfe-pupils-2025-26.zip"
    out = []
    with zipfile.ZipFile(path) as zf:
        with zf.open("data/spc_pupils_ethnicity_and_language.csv") as handle:
            reader = csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8-sig", newline=""))
            for row in reader:
                if row.get("geographic_level") != "Local authority":
                    continue
                if row.get("phase_type_grouping") != "Total":
                    continue
                if row.get("ethnicity_minor") != "Total":
                    continue
                code = (row.get("new_la_code") or "").strip()
                if not code.startswith("E"):
                    continue
                year = dfe_ay_to_ye_march(row.get("time_period") or "")
                if year is None or year < 2018:
                    continue
                lang = (row.get("language") or "").strip()
                head = _numeric(row.get("headcount") or "")
                share = _numeric(row.get("percent_of_pupils") or "")
                name = (row.get("la_name") or code).strip()
                if lang == EAL_LANG and head is not None:
                    out.append(_dfe_geo_row("dfe_eal_headcount", year, code, name, str(int(round(head))), "people"))
                    if share is not None:
                        out.append(_dfe_geo_row("dfe_eal_share", year, code, name, str(round(share, 1)), "percent"))
                elif lang == "Total" and head is not None:
                    out.append(_dfe_geo_row("dfe_pupils_total", year, code, name, str(int(round(head))), "people"))
    out.sort(key=lambda r: (r["series_id"], r["geo_code"], r["ye_march"]))
    _write_csv(CANONICAL / "dfe_pupils_lad_ye_march.csv", out)
    return out


def _dfe_geo_row(
    series_id: str,
    year: int,
    code: str,
    name: str,
    value: str,
    unit: str,
    period: str = "Jan {year}",
    source_id: str = "dfe_pupils",
    geo_type: str = "utla",
) -> dict:
    return {
        "series_id": series_id,
        "period_label": period.format(year=year),
        "ye_march": str(year),
        "geo_code": code,
        "geo_name": name,
        "geo_type": geo_type,
        "value": value,
        "unit": unit,
        "source_id": source_id,
    }


def _read_ks4_characteristics(path: Path, picked: dict[tuple[int, str], tuple[str, float]]) -> None:
    with zipfile.ZipFile(path) as zf:
        names = [
            name
            for name in zf.namelist()
            if name.endswith(".csv") and "national_characteristics_by_school_types" in name
        ]
        if not names:
            raise ValueError(f"No key stage 4 characteristics file in {path.name}")
        for name in names:
            with zf.open(name) as handle:
                reader = csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8-sig", newline=""))
                for row in reader:
                    if row.get("establishment_type_group") != "All state-funded":
                        continue
                    lang = (row.get("first_language") or "").strip()
                    if lang not in {EAL_LANG, ENG_LANG}:
                        continue
                    if any((row.get(dim) or "Total") not in {"Total", ""} for dim in KS4_TOTAL_DIMS):
                        continue
                    year = dfe_ay_to_ye_march(row.get("time_period") or "")
                    att8 = _numeric(row.get("attainment8_average") or "")
                    em95 = _numeric(row.get("engmath_95_percent") or "")
                    if year is None or att8 is None:
                        continue
                    version = (row.get("version") or "").strip()
                    prefix = "dfe_ks4_att8_eal" if lang == EAL_LANG else "dfe_ks4_att8_english"
                    em_id = "dfe_ks4_em95_eal" if lang == EAL_LANG else "dfe_ks4_em95_english"
                    for series_id, value in ((prefix, att8), (em_id, em95)):
                        if value is None:
                            continue
                        key = (year, series_id)
                        prev = picked.get(key)
                        # Revised or final beats provisional, whichever file is read first.
                        rank = {"provisional": 0, "final": 2}
                        new_rank = rank.get(version.lower(), 1)
                        old_rank = rank.get(prev[0].lower(), 1) if prev else -1
                        if prev is None or new_rank > old_rank:
                            picked[key] = (version, value)


def extract_dfe_ks4(path: Path | None = None) -> list[dict]:
    paths = [path] if path else sorted(RAW.glob("dfe-ks4-*.zip"))
    if not paths:
        paths = [RAW / "dfe-ks4-2025-26.zip"]
    picked: dict[tuple[int, str], tuple[str, float]] = {}
    for ks4_path in paths:
        if ks4_path.exists():
            _read_ks4_characteristics(ks4_path, picked)
    if not picked:
        raise ValueError("No key stage 4 rows parsed")
    by_series: dict[str, dict[int, float]] = defaultdict(dict)
    for (year, series_id), (_version, value) in picked.items():
        by_series[series_id][year] = value
    rows = _write_dfe_rows(
        CANONICAL / "dfe_ks4_england_ye_march.csv",
        by_series,
        source_id="dfe_ks4",
        period="AY {start}/{end}",
        units={
            "dfe_ks4_att8_eal": "attainment8",
            "dfe_ks4_att8_english": "attainment8",
            "dfe_ks4_em95_eal": "percent",
            "dfe_ks4_em95_english": "percent",
        },
    )
    relabelled = False
    for row in rows:
        version = picked.get((int(row["ye_march"]), row["series_id"]), ("", 0.0))[0]
        if version.lower() == "provisional" and "provisional" not in row["period_label"]:
            row["period_label"] += " provisional"
            relabelled = True
    if relabelled:
        _write_csv(CANONICAL / "dfe_ks4_england_ye_march.csv", rows)
    return rows


def extract_dfe_capacity(path: Path | None = None) -> list[dict]:
    path = path or RAW / "dfe-school-capacity-2024-25.zip"
    by_series: dict[str, dict[int, float]] = defaultdict(dict)
    with zipfile.ZipFile(path) as zf:
        with zf.open("data/capacity_national_200910-202425.csv") as handle:
            reader = csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8-sig", newline=""))
            for row in reader:
                if row.get("education_phase") != "Total":
                    continue
                year = dfe_ay_to_ye_march(row.get("time_period") or "")
                if year is None:
                    continue
                excess = _numeric(row.get("pupils_over_capacity_count") or "")
                excess_pct = _numeric(row.get("pupils_over_capacity_percent") or "")
                unfilled_pct = _numeric(row.get("unfilled_places_percent") or "")
                on_roll = _numeric(row.get("pupils_on_roll_count") or "")
                if excess is not None:
                    by_series["dfe_capacity_excess"][year] = excess
                if excess_pct is not None:
                    by_series["dfe_capacity_excess_pct"][year] = round(excess_pct, 2)
                if unfilled_pct is not None:
                    by_series["dfe_capacity_unfilled_pct"][year] = round(unfilled_pct, 1)
                if on_roll is not None:
                    by_series["dfe_capacity_on_roll"][year] = on_roll
    national = _write_dfe_rows(
        CANONICAL / "dfe_capacity_england_ye_march.csv",
        by_series,
        source_id="dfe_school_capacity",
        period="1 May {year}",
        units={
            "dfe_capacity_excess": "people",
            "dfe_capacity_excess_pct": "percent",
            "dfe_capacity_unfilled_pct": "percent",
            "dfe_capacity_on_roll": "people",
        },
    )
    extract_dfe_capacity_lad(path)
    return national


def extract_dfe_capacity_lad(path: Path | None = None) -> list[dict]:
    path = path or RAW / "dfe-school-capacity-2024-25.zip"
    out = []
    with zipfile.ZipFile(path) as zf:
        with zf.open("data/capacity_national-regional-la_200910-202425.csv") as handle:
            reader = csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8-sig", newline=""))
            for row in reader:
                if row.get("geographic_level") != "Local authority":
                    continue
                if row.get("education_phase") != "Total":
                    continue
                code = (row.get("new_la_code") or "").strip()
                if not code.startswith("E"):
                    continue
                year = dfe_ay_to_ye_march(row.get("time_period") or "")
                if year is None:
                    continue
                name = (row.get("la_name") or code).strip()
                excess = _numeric(row.get("pupils_over_capacity_count") or "")
                excess_pct = _numeric(row.get("pupils_over_capacity_percent") or "")
                on_roll = _numeric(row.get("pupils_on_roll_count") or "")
                if excess is not None:
                    out.append(
                        _dfe_geo_row(
                            "dfe_capacity_excess", year, code, name, str(int(round(excess))), "people",
                            period="1 May {year}", source_id="dfe_school_capacity",
                        )
                    )
                if excess_pct is not None:
                    out.append(
                        _dfe_geo_row(
                            "dfe_capacity_excess_pct", year, code, name, str(round(excess_pct, 2)), "percent",
                            period="1 May {year}", source_id="dfe_school_capacity",
                        )
                    )
                if on_roll is not None:
                    out.append(
                        _dfe_geo_row(
                            "dfe_capacity_on_roll", year, code, name, str(int(round(on_roll))), "people",
                            period="1 May {year}", source_id="dfe_school_capacity",
                        )
                    )
    out.sort(key=lambda r: (r["series_id"], r["geo_code"], r["ye_march"]))
    _write_csv(CANONICAL / "dfe_capacity_lad_ye_march.csv", out)
    return out


CLS_SERIES = (
    ("cls_belonging", "belong to your immediate neighbourhood", "GROUPED: Very/Fairly strongly"),
    ("cls_get_along", "different backgrounds get on well together", "GROUPED: Agree"),
    ("cls_trust", "they can be trusted", "Many of the people can be trusted"),
)


CES_TABLES = {
    "D1": ("cls_belonging", "belong to your immediate neighbourhood", "GROUPED: Very/Fairly strongly"),
    "D10": ("cls_trust", "they can be trusted", "Many of the people can be trusted"),
    "D13": ("cls_get_along", "different backgrounds get on well together", "GROUPED: Agree"),
}


def _ces_england_year(path: Path, into: dict[str, dict[int, float]]) -> None:
    """October 2025–March 2026 England headlines. Not the January–March Britain question."""
    percent_col: dict[str, int] = {}
    for sheet, row_i, cells in iter_ods_sheet_rows(path, set(CES_TABLES)):
        spec = CES_TABLES.get(sheet or "")
        if not spec:
            continue
        series_id, question_part, response = spec
        if percent_col.get(sheet or "") is None and any(
            str(cell or "").strip() == "Percentage 2025/26 (%)" for cell in cells
        ):
            percent_col[sheet or ""] = next(
                i for i, cell in enumerate(cells) if str(cell or "").strip() == "Percentage 2025/26 (%)"
            )
            continue
        col = percent_col.get(sheet or "")
        if col is None or row_i < 7:
            continue
        question = str(cells[0] if cells else "").lower()
        answer = str(cells[1] if len(cells) > 1 else "").strip()
        if question_part not in question or answer != response or col >= len(cells):
            continue
        value = _numeric(str(cells[col] or ""))
        if value is not None:
            into[series_id][2026] = round(value, 1)


def extract_community_life(path: Path | None = None, ces_path: Path | None = None) -> list[dict]:
    path = path or RAW / "community-life-survey-2024-25.ods"
    ces_path = ces_path or RAW / "community-engagement-survey-2025-26-neighbourhood.ods"
    header = None
    year_cols: list[tuple[int, int]] = []
    by_series: dict[str, dict[int, float]] = defaultdict(dict)
    for sheet, row_i, cells in iter_ods_sheet_rows(path, {"Timeseries"}):
        if row_i == 6:
            header = cells
            for i, label in enumerate(cells):
                match = CLS_YEAR.match(str(label or "").strip())
                if not match:
                    continue
                year = financial_year_to_ye_march(f"20{match.group(1)}/{match.group(2)}")
                if year:
                    year_cols.append((i, year))
            continue
        if header is None or row_i < 7:
            continue
        question = str(cells[0] if cells else "").lower()
        response = str(cells[1] if len(cells) > 1 else "").strip()
        for series_id, q_part, resp in CLS_SERIES:
            if q_part in question and response == resp:
                for i, year in year_cols:
                    if i >= len(cells):
                        continue
                    value = _numeric(str(cells[i] or ""))
                    if value is None:
                        continue
                    by_series[series_id][year] = round(value, 1)
    ces_years: set[int] = set()
    if ces_path.exists():
        before = {series_id: set(years) for series_id, years in by_series.items()}
        _ces_england_year(ces_path, by_series)
        for series_id, years in by_series.items():
            ces_years.update(set(years) - before.get(series_id, set()))
    out = []
    for series_id, by_year in by_series.items():
        for year in sorted(by_year):
            out.append(
                {
                    "series_id": series_id,
                    "period_label": f"{year - 1}/{str(year)[2:]} survey",
                    "ye_march": str(year),
                    "geo_code": "E92000001",
                    "geo_name": "England",
                    "geo_type": "country",
                    "value": str(by_year[year]),
                    "unit": "percent",
                    "source_id": "dcms_community_engagement" if year in ces_years else "dcms_community_life",
                }
            )
    out.sort(key=lambda row: (row["series_id"], int(row["ye_march"])))
    _write_csv(CANONICAL / "cls_england_ye_march.csv", out)
    return out


TA_MARCH = re.compile(r"as at 31 March (\d{4})", re.I)
LAD_CODE = re.compile(r"^E0[6-9]")
BIRTH_MIX_LABELS = {
    "uk": "All household members born in the UK",
    "outside": "All household members born outside the UK",
    "mixed": "Mix of UK-born and born-abroad members",
}


FY_SPAN = re.compile(r"^April (\d{4}) to March (\d{4})$")
TA_MARCH_LABEL = re.compile(r"^31 March (\d{4})$")
JAN_MAR = re.compile(r"January to March (\d{4})", re.I)


def _ods_march_year(path: Path) -> int | None:
    patterns = (TA_MARCH, TA_MARCH_LABEL, JAN_MAR)
    for sheet in ("Contents", "TA1"):
        for _name, _row_i, cells in iter_ods_sheet_rows(path, {sheet}, stop_after=sheet):
            text = " ".join(cells)
            for pattern in patterns:
                match = pattern.search(text)
                if match:
                    return int(match.group(1))
    return None


def _birth_mix_id(label: str) -> str | None:
    text = (label or "").strip()
    if text.startswith("All persons") and "born in the UK" in text and "outside" not in text:
        return "uk"
    if text.startswith("All persons") and "born outside the UK" in text:
        return "outside"
    if text.startswith("Mixed country of birth"):
        return "mixed"
    return None


def extract_mhclg_homelessness() -> list[dict]:
    national = extract_mhclg_homelessness_england()
    extract_mhclg_ta_lad()
    return national


def extract_mhclg_homelessness_england(
    path: Path | None = None, la_path: Path | None = None
) -> list[dict]:
    path = path or RAW / "mhclg-homelessness-england-live-tables.ods"
    la_path = la_path or RAW / "mhclg-homelessness-la-jan-mar.ods"
    ta: dict[int, float] = {}
    duty: dict[int, float] = {}
    year = None
    ta_col = None
    for _sheet, _row_i, cells in iter_ods_sheet_rows(path, {"TA1"}, stop_after="TA1"):
        if ta_col is None and any("Households in TA Total" in (cell or "") for cell in cells):
            ta_col = next(i for i, cell in enumerate(cells) if "Households in TA Total" in (cell or ""))
            continue
        label = (cells[0] if cells else "").strip()
        if ta_col is not None:
            match = TA_MARCH_LABEL.match(label)
            if not match:
                continue
            value = _numeric(cells[ta_col] if ta_col < len(cells) else "")
            if value is not None:
                ta[int(match.group(1))] = value
            continue
        if re.fullmatch(r"\d{4}", label):
            year = int(label)
        qtr = (cells[1] if len(cells) > 1 else "").strip()
        if qtr != "Q1" or year is None:
            continue
        value = _numeric(cells[3] if len(cells) > 3 else "")
        if value is not None:
            ta[year] = value
    duty_col = None
    for _sheet, _row_i, cells in iter_ods_sheet_rows(path, {"A1"}, stop_after="A1"):
        if duty_col is None and any(
            "prevention or relief duty" in (cell or "").lower() and "Total" in (cell or "") for cell in cells
        ):
            duty_col = next(
                i
                for i, cell in enumerate(cells)
                if "prevention or relief duty" in (cell or "").lower() and "Total" in (cell or "")
            )
            continue
        label = (cells[0] if cells else "").strip()
        span = FY_SPAN.match(label)
        if span and duty_col is not None:
            start, end = int(span.group(1)), int(span.group(2))
            if end != start + 1:
                continue
            value = _numeric(cells[duty_col] if duty_col < len(cells) else "")
            if value is not None:
                duty[end] = value
            continue
        fy = financial_year_to_ye_march(label)
        if fy is None or (cells[1] if len(cells) > 1 else "").strip():
            continue
        value = _numeric(cells[5] if len(cells) > 5 else "")
        if value is not None:
            duty[fy] = value
    la_year = _ods_march_year(la_path)
    if la_path.exists() and la_year and la_year not in ta:
        for _sheet, _row_i, cells in iter_ods_sheet_rows(la_path, {"TA1"}, stop_after="TA1"):
            if (cells[0] if cells else "").strip() == "E92000001":
                value = _numeric(cells[2] if len(cells) > 2 else "")
                if value is not None:
                    ta[la_year] = value
                break
    out = []
    for year, value in sorted(ta.items()):
        out.append(
            {
                "series_id": "mhclg_ta_households",
                "period_label": f"31 Mar {year}",
                "ye_march": str(year),
                "geo_code": "E92000001",
                "geo_name": "England",
                "geo_type": "country",
                "value": str(int(round(value))),
                "unit": "households",
                "source_id": "mhclg_homelessness_england",
            }
        )
    for year, value in sorted(duty.items()):
        out.append(
            {
                "series_id": "mhclg_homeless_duty",
                "period_label": f"YE Mar {year}",
                "ye_march": str(year),
                "geo_code": "E92000001",
                "geo_name": "England",
                "geo_type": "country",
                "value": str(int(round(value))),
                "unit": "households",
                "source_id": "mhclg_homelessness_england",
            }
        )
    _write_csv(CANONICAL / "mhclg_homelessness_england_ye_march.csv", out)
    return out


def extract_mhclg_ta_lad(path: Path | None = None) -> list[dict]:
    path = path or RAW / "mhclg-homelessness-la-jan-mar.ods"
    year = _ods_march_year(path)
    if year is None:
        raise ValueError(f"No 31 March year on Contents of {path.name}")
    out = []
    for _sheet, _row_i, cells in iter_ods_sheet_rows(path, {"TA1"}, stop_after="TA1"):
        code = (cells[0] if cells else "").strip()
        if not LAD_CODE.match(code):
            continue
        name = (cells[1] if len(cells) > 1 else "").strip()
        value = _numeric(cells[2] if len(cells) > 2 else "")
        if value is None or not name:
            continue
        out.append(
            {
                "series_id": "mhclg_ta_households",
                "period_label": f"31 Mar {year}",
                "ye_march": str(year),
                "geo_code": code,
                "geo_name": name,
                "geo_type": "lad",
                "value": str(int(round(value))),
                "unit": "households",
                "source_id": "mhclg_homelessness_la",
            }
        )
    out.sort(key=lambda row: row["geo_name"])
    _write_csv(CANONICAL / "mhclg_ta_lad.csv", out)
    return out


MIGRANT_GRANT_RE = re.compile(
    r"\b(refugees?|asylum(?:[- ]seekers?)?|migrants?|immigra(?:nt|nts|tion)|displaced people)\b",
    re.I,
)
LAD_ANY = re.compile(r"^(?:E0[6-9]|W06|S12|N09)\d{6}$")
LAD_EW = re.compile(r"^(?:E0[6-9]|W06)\d{6}$")
ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
EXCEL_EPOCH = date(1899, 12, 30)


def _norm_key(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").replace("\xa0", " ").strip()).lower()


def _cell_map(header: dict[str, str], cells: dict[str, str]) -> dict[str, str]:
    out = {}
    for col, name in header.items():
        out[_norm_key(name)] = (cells.get(col) or "").strip()
    return out


def _award_date(raw: str) -> date | None:
    text = (raw or "").strip()
    if not text:
        return None
    match = ISO_DATE.match(text)
    if match:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    if re.fullmatch(r"\d+(\.\d+)?", text):
        serial = float(text)
        if serial > 20000:
            return EXCEL_EPOCH + timedelta(days=int(serial))
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _ye_march(day: date) -> int:
    return day.year + 1 if day.month >= 4 else day.year


def _la_code(row: dict[str, str]) -> str | None:
    typed = []
    untyped = []
    for key, value in row.items():
        if key.endswith("geographic code type"):
            prefix = key[: -len("geographic code type")].rstrip(" :")
            code_key = f"{prefix} geographic code".strip()
            code = (row.get(code_key) or "").strip()
            typed.append(((value or "").strip().upper(), code))
        elif key.endswith("geographic code") and "type" not in key:
            untyped.append(value.strip())
    for typ, code in typed:
        if typ == "LA" and LAD_ANY.match(code):
            return code
    for code in untyped:
        if LAD_ANY.match(code):
            return code
    classic = (row.get("recipient district geographic code") or "").strip()
    if LAD_ANY.match(classic):
        return classic
    return None


def _iter_tnl_grant_rows():
    folder = RAW / "tnl-grants"
    for path in sorted(folder.glob("*.xlsx")):
        for sheet in xlsx_sheet_names(path):
            header = None
            for _row_i, cells in iter_xlsx_rows(path, sheet):
                if header is None:
                    values = [_norm_key(v) for v in cells.values() if v]
                    if "identifier" in values and "amount awarded" in values:
                        header = dict(cells)
                    continue
                yield _cell_map(header, cells)


def extract_tnl_community_fund() -> list[dict]:
    grants: dict[str, dict] = {}
    max_day: date | None = None
    for row in _iter_tnl_grant_rows():
        ident = row.get("identifier") or ""
        amount = _numeric(row.get("amount awarded") or "")
        day = _award_date(row.get("award date") or "")
        currency = (row.get("currency") or "GBP").upper()
        if not ident or amount is None or day is None:
            continue
        if currency and currency not in {"GBP", "£"}:
            continue
        if max_day is None or day > max_day:
            max_day = day
        text = " ".join(
            part
            for part in (
                row.get("title") or "",
                row.get("description") or "",
                row.get("recipient org:name") or "",
            )
            if part
        )
        rec = {
            "identifier": ident,
            "ye_march": _ye_march(day),
            "amount": amount,
            "migrant": bool(MIGRANT_GRANT_RE.search(text)),
            "lad": _la_code(row),
        }
        grants[ident] = rec
    if not grants or max_day is None:
        raise ValueError("No Community Fund grants parsed")
    drop_year = _ye_march(max_day) if max_day.month >= 4 else None
    totals: dict[int, float] = defaultdict(float)
    migrant_gbp: dict[int, float] = defaultdict(float)
    migrant_n: dict[int, int] = defaultdict(int)
    lad_gbp: dict[tuple[int, str], float] = defaultdict(float)
    lad_n: dict[tuple[int, str], int] = defaultdict(int)
    lad_names: dict[str, str] = {}
    for rec in grants.values():
        year = rec["ye_march"]
        if drop_year is not None and year == drop_year:
            continue
        totals[year] += rec["amount"]
        if rec["migrant"]:
            migrant_gbp[year] += rec["amount"]
            migrant_n[year] += 1
            code = rec["lad"]
            if code and LAD_EW.match(code):
                lad_gbp[(year, code)] += rec["amount"]
                lad_n[(year, code)] += 1
    national = []
    for year in sorted(totals):
        total = totals[year]
        sliced = migrant_gbp.get(year, 0.0)
        national.append(
            {
                "series_id": "tnl_grants_gbp",
                "period_label": f"YE Mar {year}",
                "ye_march": str(year),
                "geo_code": "K02000001",
                "geo_name": "United Kingdom",
                "geo_type": "country",
                "value": str(int(round(total))),
                "unit": "pounds",
                "source_id": "tnl_community_fund_grants",
            }
        )
        national.append(
            {
                "series_id": "tnl_refugee_gbp",
                "period_label": f"YE Mar {year}",
                "ye_march": str(year),
                "geo_code": "K02000001",
                "geo_name": "United Kingdom",
                "geo_type": "country",
                "value": str(int(round(sliced))),
                "unit": "pounds",
                "source_id": "tnl_community_fund_grants",
            }
        )
        national.append(
            {
                "series_id": "tnl_refugee_n",
                "period_label": f"YE Mar {year}",
                "ye_march": str(year),
                "geo_code": "K02000001",
                "geo_name": "United Kingdom",
                "geo_type": "country",
                "value": str(migrant_n.get(year, 0)),
                "unit": "grants",
                "source_id": "tnl_community_fund_grants",
            }
        )
        share = round(100.0 * sliced / total, 2) if total else 0.0
        national.append(
            {
                "series_id": "tnl_refugee_share",
                "period_label": f"YE Mar {year}",
                "ye_march": str(year),
                "geo_code": "K02000001",
                "geo_name": "United Kingdom",
                "geo_type": "country",
                "value": str(share),
                "unit": "percent",
                "source_id": "tnl_community_fund_grants",
            }
        )
    _write_csv(CANONICAL / "tnl_grants_uk_ye_march.csv", national)
    local = []
    for (year, code), value in sorted(lad_gbp.items()):
        local.append(
            {
                "series_id": "tnl_refugee_gbp",
                "period_label": f"YE Mar {year}",
                "ye_march": str(year),
                "geo_code": code,
                "geo_name": code,
                "geo_type": "lad",
                "value": str(int(round(value))),
                "unit": "pounds",
                "n_grants": str(lad_n[(year, code)]),
                "source_id": "tnl_community_fund_grants",
            }
        )
    if local:
        _write_csv(CANONICAL / "tnl_refugee_lad.csv", local)
    print(
        f"tnl grants {len(grants)} unique; years {min(totals)}-{max(totals)}; "
        f"dropped incomplete {drop_year}; keyword awards {sum(migrant_n.values())}"
    )
    return national


def extract_overcrowd_birth(path: Path | None = None) -> dict:
    path = path or RAW / "ons-overcrowding-household-characteristics-2021.xlsx"
    rows = read_xlsx_sheet(path, "9")
    groups = []
    for row in rows:
        if (row.get("A") or "") != "E92000001":
            continue
        mix_id = _birth_mix_id(row.get("C") or "")
        if not mix_id:
            continue
        crowded = _numeric(row.get("D") or "") or 0.0
        standard = _numeric(row.get("E") or "") or 0.0
        plus1 = _numeric(row.get("F") or "") or 0.0
        plus2 = _numeric(row.get("G") or "") or 0.0
        total = crowded + standard + plus1 + plus2
        groups.append(
            {
                "id": mix_id,
                "label": BIRTH_MIX_LABELS[mix_id],
                "overcrowded": int(round(crowded)),
                "households": int(round(total)),
                "share": round(100.0 * crowded / total, 1) if total else None,
            }
        )
    order = {key: i for i, key in enumerate(("uk", "outside", "mixed"))}
    groups.sort(key=lambda row: order.get(row["id"], 9))
    snapshot = {
        "year": "2021",
        "geo_name": "England",
        "note": (
            "Census Day 21 March 2021. Occupancy rating of −1 or fewer bedrooms than the bedroom standard. "
            "Households, not people. Country of birth of household members is not immigration status."
        ),
        "groups": groups,
    }
    dump_json(CANONICAL / "census_overcrowd_birth_snapshot.json", snapshot)
    return snapshot


def _write_dfe_rows(
    path: Path,
    by_series: dict[str, dict[int, float]],
    source_id: str,
    period: str,
    units: dict[str, str],
) -> list[dict]:
    out = []
    for series_id, by_year in by_series.items():
        unit = units[series_id]
        for year in sorted(by_year):
            value = by_year[year]
            if period.startswith("AY"):
                label = f"AY {year - 1}/{str(year)[2:]}"
            elif "{start}" in period:
                label = period.format(start=year - 1, end=str(year)[2:], year=year)
            else:
                label = period.format(year=year)
            if unit == "people":
                text = str(int(round(value)))
            elif unit == "percent":
                text = str(value)
            else:
                text = str(value)
            out.append(
                {
                    "series_id": series_id,
                    "period_label": label,
                    "ye_march": str(year),
                    "geo_code": "E92000001",
                    "geo_name": "England",
                    "geo_type": "country",
                    "value": text,
                    "unit": unit,
                    "source_id": source_id,
                }
            )
    out.sort(key=lambda row: (row["series_id"], int(row["ye_march"])))
    _write_csv(path, out)
    return out


CORE_NAT = {
    "UK national": "uk",
    "EEA countries": "eea",
    "All other countries": "other",
}


def extract_core_lettings(path: Path | None = None) -> list[dict]:
    path = path or RAW / "mhclg-core-tenants-2024-25.ods"
    counts: dict[int, dict[str, float]] = defaultdict(dict)
    shares: dict[int, dict[str, float]] = defaultdict(dict)
    for _sheet, _row_i, cells in iter_ods_sheet_rows(path, {"Table_3e"}, stop_after="Table_3e"):
        year = financial_year_to_ye_march((cells[0] if cells else "") or "")
        key = CORE_NAT.get((cells[1] if len(cells) > 1 else "").strip())
        value = _numeric(cells[2] if len(cells) > 2 else "")
        if year and key and value is not None:
            counts[year][key] = value
    for _sheet, _row_i, cells in iter_ods_sheet_rows(path, {"Table_3ei"}, stop_after="Table_3ei"):
        year = financial_year_to_ye_march((cells[0] if cells else "") or "")
        key = CORE_NAT.get((cells[1] if len(cells) > 1 else "").strip())
        value = _numeric(cells[2] if len(cells) > 2 else "")
        if year and key and value is not None:
            shares[year][key] = round(value, 1)
    out: list[dict] = []
    for year in sorted(counts):
        groups = counts[year]
        total = sum(groups.values())
        period = f"{year - 1}/{str(year)[2:]}"
        specs = [
            ("core_lets_total", total, "lettings"),
            ("core_lets_uk", groups.get("uk"), "lettings"),
            ("core_lets_eea", groups.get("eea"), "lettings"),
            ("core_lets_other", groups.get("other"), "lettings"),
            ("core_lets_uk_share", shares.get(year, {}).get("uk"), "percent"),
            ("core_lets_other_share", shares.get(year, {}).get("other"), "percent"),
        ]
        for series_id, value, unit in specs:
            if value is None:
                continue
            out.append(
                {
                    "series_id": series_id,
                    "period_label": period,
                    "ye_march": str(year),
                    "geo_code": "E92000001",
                    "geo_name": "England",
                    "geo_type": "country",
                    "value": str(int(round(value)) if unit == "lettings" else value),
                    "unit": unit,
                    "source_id": "mhclg_core_lettings",
                }
            )
    if not out:
        raise ValueError("No CORE lettings nationality rows parsed")
    _write_csv(CANONICAL / "mhclg_core_lettings_england_ye_march.csv", out)
    return out


TELFORD_WREKIN = "E06000020"
YEAR_COL = re.compile(r"^\d{4}$")


def _wait_period(year: int) -> str:
    # Table 600 note 3: to 2017-18 the snapshot is 1 April; from 2018-19 it is 31 March.
    return f"1 Apr {year}" if year <= 2018 else f"31 Mar {year}"


def extract_waiting_lists(path: Path | None = None) -> list[dict]:
    path = path or RAW / "mhclg-live-table-600.ods"
    national = extract_waiting_list_england(path)
    extract_waiting_list_lad(path)
    return national


def extract_waiting_list_england(path: Path | None = None) -> list[dict]:
    path = path or RAW / "mhclg-live-table-600.ods"
    header: list[str] | None = None
    years: dict[int, int] = {}
    england: list[str] | None = None
    for _sheet, _row_i, cells in iter_ods_sheet_rows(
        path, {"Regional_Data"}, stop_after="Regional_Data"
    ):
        first = (cells[0] if cells else "").strip()
        if first == "Area code":
            header = cells
            years = {
                int(name): i
                for i, name in enumerate(header)
                if YEAR_COL.fullmatch((name or "").strip())
            }
            continue
        if header and first == "E92000001":
            england = cells
            break
    if not years or england is None:
        raise ValueError(f"No England waiting-list row in {path.name}")
    out = []
    for year, idx in sorted(years.items()):
        value = _numeric(england[idx] if idx < len(england) else "")
        if value is None:
            continue
        out.append(
            {
                "series_id": "mhclg_waiting_households",
                "period_label": _wait_period(year),
                "ye_march": str(year),
                "geo_code": "E92000001",
                "geo_name": "England",
                "geo_type": "country",
                "value": str(int(round(value))),
                "unit": "households",
                "source_id": "mhclg_wait_lists",
            }
        )
    if not out:
        raise ValueError("No England waiting-list years parsed")
    _write_csv(CANONICAL / "mhclg_waiting_list_england_ye_march.csv", out)
    return out


def extract_waiting_list_lad(path: Path | None = None) -> list[dict]:
    path = path or RAW / "mhclg-live-table-600.ods"
    header: list[str] | None = None
    year_idx: dict[int, int] = {}
    latest_year: int | None = None
    code_i = name_i = lad24_i = lad24nm_i = None
    totals: dict[str, float] = defaultdict(float)
    names: dict[str, str] = {}
    for _sheet, _row_i, cells in iter_ods_sheet_rows(
        path, {"Local_Authority_Data"}, stop_after="Local_Authority_Data"
    ):
        first = (cells[0] if cells else "").strip()
        if first == "Local authority code":
            header = cells
            lookup = {(name or "").strip(): i for i, name in enumerate(header)}
            code_i = lookup.get("Local authority code")
            name_i = lookup.get("Local authority")
            lad24_i = lookup.get("LAD25CD") or lookup.get("LAD24CD")
            lad24nm_i = lookup.get("LAD25NM") or lookup.get("LAD24NM")
            year_idx = {
                int(name): i
                for i, name in enumerate(header)
                if YEAR_COL.fullmatch((name or "").strip())
            }
            latest_year = max(year_idx) if year_idx else None
            continue
        if header is None or code_i is None or latest_year is None:
            continue
        raw_code = (cells[code_i] if code_i < len(cells) else "").strip()
        if not LAD_CODE.match(raw_code):
            continue
        current = (
            (cells[lad24_i] if lad24_i is not None and lad24_i < len(cells) else "")
            or ""
        ).strip() or raw_code
        if not LAD_CODE.match(current) or current == TELFORD_WREKIN:
            continue
        idx = year_idx[latest_year]
        value = _numeric(cells[idx] if idx < len(cells) else "")
        if value is None:
            continue
        totals[current] += value
        names[current] = (
            (cells[lad24nm_i] if lad24nm_i is not None and lad24nm_i < len(cells) else "")
            or ""
        ).strip() or (cells[name_i] if name_i is not None and name_i < len(cells) else "").strip()
    if not totals or latest_year is None:
        raise ValueError("No local-authority waiting-list rows parsed")
    out = []
    for code, value in totals.items():
        name = names.get(code)
        if not name:
            continue
        out.append(
            {
                "series_id": "mhclg_waiting_households",
                "period_label": _wait_period(latest_year),
                "ye_march": str(latest_year),
                "geo_code": code,
                "geo_name": name,
                "geo_type": "lad",
                "value": str(int(round(value))),
                "unit": "households",
                "source_id": "mhclg_wait_lists",
            }
        )
    out.sort(key=lambda row: row["geo_name"])
    _write_csv(CANONICAL / "mhclg_waiting_lad.csv", out)
    return out


def _field(rec: dict, *names: str) -> str:
    stripped = {str(k).strip(): v for k, v in rec.items()}
    for name in names:
        if name in rec and rec[name] not in (None, ""):
            return str(rec[name])
        if name in stripped and stripped[name] not in (None, ""):
            return str(stripped[name])
    return ""


def extract_asylum_claims(
    claims_path: Path | None = None,
    backlog_path: Path | None = None,
) -> list[dict]:
    claims_path = claims_path or RAW / "asylum-claims-datasets-mar-2026.xlsx"
    backlog_path = backlog_path or RAW / "asylum-claims-awaiting-decision-datasets-mar-2026.xlsx"
    claims: dict[int, float] = defaultdict(float)
    decisions: dict[int, float] = defaultdict(float)
    protection: dict[int, float] = defaultdict(float)
    claim_q: dict[int, set[str]] = defaultdict(set)
    decision_q: dict[int, set[str]] = defaultdict(set)
    for rec in iter_xlsx_records(claims_path, "Data_Asy_D01"):
        ye = quarter_to_ye_march(_field(rec, "Quarter"))
        value = _numeric(_field(rec, "Claims"))
        if ye is None or value is None:
            continue
        claims[ye] += value
        claim_q[ye].add(_field(rec, "Quarter"))
    for rec in iter_xlsx_records(claims_path, "Data_Asy_D02"):
        ye = quarter_to_ye_march(_field(rec, "Quarter"))
        value = _numeric(_field(rec, "Decisions"))
        if ye is None or value is None:
            continue
        decisions[ye] += value
        decision_q[ye].add(_field(rec, "Quarter"))
        if _field(rec, "Case outcome group") == "Grant of Protection":
            protection[ye] += value
    backlog: dict[int, float] = defaultdict(float)
    for rec in iter_xlsx_records(backlog_path, "Data_Asy_D03"):
        match = MAR_DATE.match(_field(rec, "Date (as at...)").strip())
        if not match:
            continue
        value = _numeric(_field(rec, "Claims"))
        if value is None:
            continue
        backlog[int(match.group(1))] += value
    out: list[dict] = []

    def add(series_id: str, year: int, value: float, unit: str, source_id: str, label: str) -> None:
        out.append(
            {
                "series_id": series_id,
                "period_label": label,
                "ye_march": str(year),
                "geo_code": "K02000001",
                "geo_name": "United Kingdom",
                "geo_type": "country",
                "value": str(int(round(value))),
                "unit": unit,
                "source_id": source_id,
            }
        )

    for year in sorted(claims):
        if len(claim_q[year]) < 4:
            continue
        add("ho_asylum_claims", year, claims[year], "people", "ho_asylum_claims", f"YE Mar {year}")
    for year in sorted(decisions):
        if len(decision_q[year]) < 4:
            continue
        add("ho_asylum_decisions", year, decisions[year], "initial_decisions", "ho_asylum_claims", f"YE Mar {year}")
        add("ho_asylum_protection", year, protection.get(year, 0.0), "initial_decisions", "ho_asylum_claims", f"YE Mar {year}")
    for year in sorted(backlog):
        add("ho_asylum_backlog", year, backlog[year], "people", "ho_asylum_backlog", f"31 Mar {year}")
    if not out:
        raise ValueError("No asylum claims, decisions or backlog rows parsed")
    _write_csv(CANONICAL / "ho_asylum_claims_uk_ye_march.csv", out)
    return out


def _settlement_sheet(path: Path) -> str:
    """Quarterly decisions moved from Se_D02 to Se_D01 in the November 2026 edition."""
    names = set(xlsx_sheet_names(path))
    for sheet in ("Data_Se_D01", "Data_Se_D02"):
        if sheet not in names:
            continue
        for rec in iter_xlsx_records(path, sheet):
            if _field(rec, "Quarter") and _field(rec, "Case Outcome", "Outcome"):
                return sheet
            break
    return "Data_Se_D02"


def extract_settlement(path: Path | None = None) -> list[dict]:
    path = path or RAW / "settlement-datasets-mar-2026.xlsx"
    grants: dict[int, float] = defaultdict(float)
    quarters: dict[int, set[str]] = defaultdict(set)
    for rec in iter_xlsx_records(path, _settlement_sheet(path)):
        outcome = _field(rec, "Case Outcome", "Outcome").strip().lower()
        if outcome not in {"grant", "granted"}:
            continue
        applicant = _field(rec, "Applicant type").strip().lower()
        if applicant not in {"all", "main applicant", "dependant"}:
            continue
        ye = quarter_to_ye_march(_field(rec, "Quarter"))
        value = _numeric(_field(rec, "Decisions", "Decisions "))
        if ye is None or value is None:
            continue
        grants[ye] += value
        quarters[ye].add(_field(rec, "Quarter"))
    out = []
    for year in sorted(grants):
        if len(quarters[year]) < 4:
            continue
        out.append(
            {
                "series_id": "ho_settlement_grants",
                "period_label": f"YE Mar {year}",
                "ye_march": str(year),
                "geo_code": "K02000001",
                "geo_name": "United Kingdom",
                "geo_type": "country",
                "value": str(int(round(grants[year]))),
                "unit": "settlement_grants",
                "source_id": "ho_settlement",
            }
        )
    _write_csv(CANONICAL / "ho_settlement_uk_ye_march.csv", out)
    return out


def extract_citizenship(path: Path | None = None) -> list[dict]:
    path = path or RAW / "citizenship-datasets-mar-2026.xlsx"
    grants: dict[int, float] = defaultdict(float)
    quarters: dict[int, set[str]] = defaultdict(set)
    for rec in iter_xlsx_records(path, "Data_Cit_D02"):
        ye = quarter_to_ye_march(_field(rec, "Quarter"))
        value = _numeric(_field(rec, "Grants"))
        if ye is None or value is None:
            continue
        grants[ye] += value
        quarters[ye].add(_field(rec, "Quarter"))
    out = []
    for year in sorted(grants):
        if len(quarters[year]) < 4:
            continue
        out.append(
            {
                "series_id": "ho_citizenship_grants",
                "period_label": f"YE Mar {year}",
                "ye_march": str(year),
                "geo_code": "K02000001",
                "geo_name": "United Kingdom",
                "geo_type": "country",
                "value": str(int(round(grants[year]))),
                "unit": "citizenship_grants",
                "source_id": "ho_citizenship",
            }
        )
    _write_csv(CANONICAL / "ho_citizenship_uk_ye_march.csv", out)
    return out


def extract_hpi(path: Path | None = None) -> list[dict]:
    path = path or RAW / "uk-hpi-full.csv"
    england: dict[int, float] = {}
    latest_lad: dict[str, tuple[int, float, str]] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for rec in csv.DictReader(handle):
            match = MAR_DAY.match((rec.get("Date") or "").strip())
            if not match:
                continue
            price = _numeric(rec.get("AveragePrice") or "")
            code = (rec.get("AreaCode") or "").strip()
            name = (rec.get("RegionName") or "").strip()
            if price is None:
                continue
            year = int(match.group(1))
            if code == "E92000001":
                england[year] = price
            elif LAD_EW.match(code) and name:
                prev = latest_lad.get(code)
                if not prev or year > prev[0]:
                    latest_lad[code] = (year, price, name)
    if not england:
        raise ValueError("No England March UK HPI prices parsed")
    national = []
    for year, value in sorted(england.items()):
        national.append(
            {
                "series_id": "uk_hpi_england",
                "period_label": f"Mar {year}",
                "ye_march": str(year),
                "geo_code": "E92000001",
                "geo_name": "England",
                "geo_type": "country",
                "value": str(int(round(value))),
                "unit": "gbp",
                "source_id": "uk_hpi",
            }
        )
    _write_csv(CANONICAL / "uk_hpi_england_ye_march.csv", national)
    if not latest_lad:
        raise ValueError("No local-authority March UK HPI prices parsed")
    lad_out = []
    for code, (year, value, name) in latest_lad.items():
        lad_out.append(
            {
                "series_id": "uk_hpi_england",
                "period_label": f"Mar {year}",
                "ye_march": str(year),
                "geo_code": code,
                "geo_name": name,
                "geo_type": "lad",
                "value": str(int(round(value))),
                "unit": "gbp",
                "source_id": "uk_hpi",
            }
        )
    lad_out.sort(key=lambda row: row["geo_name"])
    _write_csv(CANONICAL / "uk_hpi_lad.csv", lad_out)
    return national


MJ_INITIAL_GROUPS = {
    "Work": "work",
    "Family": "family",
    "Study": "study",
    "Asylum": "asylum",
}


def extract_migrant_journey(
    detailed_path: Path | None = None,
    summary_path: Path | None = None,
) -> list[dict]:
    detailed_path = detailed_path or RAW / "migrant-journey-detailed-datasets-2025.xlsx"
    summary_path = summary_path or RAW / "migrant-journey-summary-tables-2025.ods"
    settled_all: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    settled_parts: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    d02_apps: set[str] = set()
    for rec in iter_xlsx_records(detailed_path, "Data - MJ_D02"):
        app = _field(rec, "Applicant type")
        d02_apps.add(app)
        year = _numeric(_field(rec, "Year of settlement"))
        value = _numeric(_field(rec, "Grants of settlement"))
        group = _field(rec, "Initial leave type group")
        if year is None or value is None or not group:
            continue
        if app not in {"All", "Main applicant", "Dependant"}:
            continue
        year_i = int(year)
        settled_all["total"][year_i] += value
        key = MJ_INITIAL_GROUPS.get(group)
        if key:
            settled_all[key][year_i] += value
    settled = settled_all

    journeys: dict[int, float] = defaultdict(float)
    five: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    five_total: dict[int, float] = defaultdict(float)
    d01_apps: set[str] = set()
    for rec in iter_xlsx_records(detailed_path, "Data - MJ_D01 "):
        app = _field(rec, "Applicant type")
        d01_apps.add(app)
        if app not in {"All", "Main applicant", "Dependant"}:
            continue
        start = _numeric(_field(rec, "Year of initial leave"))
        end = _numeric(_field(rec, "Year"))
        value = _numeric(_field(rec, "Journeys"))
        lag = _field(rec, "Years into journey")
        status = _field(rec, "Immigration Status at end of year")
        if start is None or end is None or value is None:
            continue
        start_i, end_i = int(start), int(end)
        if lag == "0 to 1 years" and start_i == end_i:
            journeys[start_i] += value
        if lag == "5 to 6 years":
            five_total[end_i] += value
            if status == "Expired":
                five["expired"][end_i] += value
            elif status == "Indefinite leave to remain":
                five["ilr"][end_i] += value
            elif status == "Valid leave to remain":
                five["valid"][end_i] += value

    out: list[dict] = []

    def add(series_id: str, year: int, value: float, unit: str, label: str) -> None:
        out.append(
            {
                "series_id": series_id,
                "period_label": label,
                "ye_march": str(year),
                "geo_code": "K02000001",
                "geo_name": "United Kingdom",
                "geo_type": "country",
                "value": str(round(value, 1) if unit.startswith("percent") else int(round(value))),
                "unit": unit,
                "source_id": "ho_migrant_journey",
            }
        )

    for year in sorted(settled["total"]):
        add("ho_mj_settlement", year, settled["total"][year], "settlement_grants", f"CY {year}")
        for key in ("work", "family", "study", "asylum"):
            if year in settled[key]:
                add(f"ho_mj_settlement_{key}", year, settled[key][year], "settlement_grants", f"CY {year}")
    for year in sorted(journeys):
        add("ho_mj_journeys", year, journeys[year], "journeys", f"CY {year}")
    for year in sorted(five_total):
        denom = five_total[year]
        if not denom:
            continue
        add("ho_mj_expired_share_5y", year, 100.0 * five["expired"][year] / denom, "percent", f"CY {year}")
        add("ho_mj_ilr_share_5y", year, 100.0 * five["ilr"][year] / denom, "percent", f"CY {year}")
        add("ho_mj_valid_share_5y", year, 100.0 * five["valid"][year] / denom, "percent", f"CY {year}")
    if not settled["total"]:
        raise ValueError("No migrant-journey settlement rows parsed")
    _write_csv(CANONICAL / "ho_migrant_journey_uk_calendar.csv", out)
    snapshot = _mj_cohort_snapshot(summary_path)
    snapshot["d02_applicant_types"] = sorted(d02_apps)
    snapshot["d01_applicant_types"] = sorted(d01_apps)
    dump_json(CANONICAL / "ho_migrant_journey_snapshot.json", snapshot)
    return out


def _mj_cohort_snapshot(summary_path: Path) -> dict:
    wanted = {"All leave types", "Asylum", "Family", "Study", "Work"}
    cohorts = {}
    for sheet, initial_year in (("MJ_01", "2015"), ("MJ_03", "2020")):
        for _sheet, _row_i, cells in iter_ods_sheet_rows(summary_path, sheet_names={sheet}):
            if len(cells) < 5:
                continue
            name = (cells[0] or "").strip()
            if name not in wanted:
                continue
            expired, ilr, valid, total = (_numeric(cells[i]) for i in range(1, 5))
            if total is None:
                continue
            key = "all" if name == "All leave types" else name.lower()
            cohorts.setdefault(initial_year, {})[key] = {
                "expired": int(round(expired or 0)),
                "ilr": int(round(ilr or 0)),
                "valid": int(round(valid or 0)),
                "total": int(round(total)),
            }
    return {"end_year": "2025", "cohorts": cohorts}


def extract_pipr(path: Path | None = None) -> list[dict]:
    path = path or RAW / "ons-pipr-monthly.xlsx"
    england: dict[int, float] = {}
    latest_lad: dict[str, tuple[int, float, str]] = {}
    for rec in iter_xlsx_records(path, "Table 1"):
        day = _excel_date(rec.get("Time period") or "")
        if day is None or day.month != 3:
            continue
        rent = _numeric(rec.get("Rental price") or "")
        if rent is None:
            continue
        code = (rec.get("Area code") or "").strip()
        name = (rec.get("Area name") or "").strip()
        if code == "E92000001":
            england[day.year] = rent
        elif LAD_EW.match(code) and name:
            prev = latest_lad.get(code)
            if not prev or day.year > prev[0]:
                latest_lad[code] = (day.year, rent, name)
    if not england:
        raise ValueError("No England March PIPR rents parsed")
    national = []
    for year, value in sorted(england.items()):
        national.append(
            {
                "series_id": "ons_pipr_rent",
                "period_label": f"Mar {year}",
                "ye_march": str(year),
                "geo_code": "E92000001",
                "geo_name": "England",
                "geo_type": "country",
                "value": str(int(round(value))),
                "unit": "gbp_per_month",
                "source_id": "ons_pipr",
            }
        )
    _write_csv(CANONICAL / "ons_pipr_england_ye_march.csv", national)
    if not latest_lad:
        raise ValueError("No local-authority March PIPR rents parsed")
    lad_out = []
    for code, (year, value, name) in latest_lad.items():
        lad_out.append(
            {
                "series_id": "ons_pipr_rent",
                "period_label": f"Mar {year}",
                "ye_march": str(year),
                "geo_code": code,
                "geo_name": name,
                "geo_type": "lad",
                "value": str(int(round(value))),
                "unit": "gbp_per_month",
                "source_id": "ons_pipr",
            }
        )
    lad_out.sort(key=lambda row: row["geo_name"])
    _write_csv(CANONICAL / "ons_pipr_lad.csv", lad_out)
    return national


def _write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        raise ValueError(f"No rows to write for {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
