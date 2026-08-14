from __future__ import annotations

import csv
import io
import re
import zipfile
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

from .catalog import CANONICAL, RAW, norm_force
from .extract import _write_csv
from .tables import NS_REL, NS_XLSX

UK_BIRTH_PREFIX = "Europe: United Kingdom:"
CHILD_AGES = set(range(16))  # 0–15; contact CSA codes name under-13 or under-16 victims


def extract_lookup(path: Path | None = None) -> list[dict]:
    path = path or RAW / "lad-csp-pfa-april2025.csv"
    seen: dict[str, dict] = {}
    full: list[dict] = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            lad = row["LAD25CD"]
            rec = {
                "lad_code": lad,
                "lad_name": row["LAD25NM"],
                "csp_code": row["CSP25CD"],
                "csp_name": row["CSP25NM"],
                "pfa_code": row["PFA25CD"],
                "pfa_name": row["PFA25NM"],
                "pfa_key": norm_force(row["PFA25NM"]),
            }
            full.append(rec)
            seen[lad] = rec
    rows = list(seen.values())
    _write_csv(CANONICAL / "lad_csp_pfa.csv", rows)
    _write_csv(CANONICAL / "csp_lad_pfa.csv", full)
    return rows


def extract_ctyua(path: Path | None = None) -> list[dict]:
    path = path or RAW / "lad-ctyua-april2025.csv"
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            lad = row["LAD25CD"]
            cty = row["CTYUA25CD"]
            if not lad.startswith(("E", "W")):
                continue
            rows.append(
                {
                    "lad_code": lad,
                    "lad_name": row["LAD25NM"],
                    "ctyua_code": cty,
                    "ctyua_name": row["CTYUA25NM"],
                }
            )
    _write_csv(CANONICAL / "lad_ctyua.csv", rows)
    return rows


def extract_mye_children(path: Path | None = None) -> list[dict]:
    path = path or RAW / "mye-ew-2011-2025.xlsx"
    year_cols = {chr(ord("F") + i): 2011 + i for i in range(15)}  # 2011–2025
    totals: dict[tuple[str, str, int], float] = defaultdict(float)
    people: dict[tuple[str, str, int], float] = defaultdict(float)
    names: dict[str, str] = {}
    with zipfile.ZipFile(path) as zf:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.findall(f"{NS_XLSX}si"):
                shared.append("".join(t.text or "" for t in si.iter(NS_XLSX + "t")))
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rid_to_target = {}
        for rel in rels:
            rid = rel.get(NS_REL + "id") or rel.get("Id")
            if rid:
                rid_to_target[rid] = rel.get("Target")
        workbook = ET.fromstring(zf.read("xl/workbook.xml"))
        target = None
        for sheet in workbook.findall(f"{NS_XLSX}sheets/{NS_XLSX}sheet"):
            if sheet.get("name") == "MYEB1":
                target = rid_to_target[sheet.get(NS_REL + "id")]
                if not target.startswith("xl/"):
                    target = "xl/" + target.lstrip("/")
                break
        if not target:
            raise KeyError("MYEB1")
        current_row = 0
        cells: dict[str, str] = {}
        with zf.open(target) as handle:
            for event, elem in ET.iterparse(handle, events=("start", "end")):
                if event == "start" and elem.tag == NS_XLSX + "row":
                    current_row = int(elem.get("r") or 0)
                    cells = {}
                elif event == "end" and elem.tag == NS_XLSX + "c":
                    ref = elem.get("r")
                    if not ref:
                        continue
                    col = re.match(r"[A-Z]+", ref).group(0)
                    value_el = elem.find(NS_XLSX + "v")
                    if value_el is None or value_el.text is None:
                        continue
                    value = value_el.text
                    if elem.get("t") == "s":
                        value = shared[int(value)]
                    cells[col] = value
                    elem.clear()
                elif event == "end" and elem.tag == NS_XLSX + "row":
                    if current_row >= 3:
                        lad = cells.get("A") or ""
                        try:
                            age = int(float(cells.get("E") or ""))
                        except (TypeError, ValueError):
                            age = None
                        if lad.startswith("E") or lad.startswith("W"):
                            if age is not None:
                                names[lad] = cells.get("B") or lad
                                for col, year in year_cols.items():
                                    try:
                                        n = float(cells.get(col) or 0)
                                    except ValueError:
                                        continue
                                    people[(lad, names[lad], year)] += n
                                    if age in CHILD_AGES:
                                        totals[(lad, names[lad], year)] += n
                    elem.clear()
    rows = []
    for (lad, name, year), value in sorted(totals.items()):
        rows.append(
            {
                "series_id": "mye_children_0_15",
                "period_label": f"mid-{year}",
                "ye_march": str(year + 1),
                "geo_code": lad,
                "geo_name": name,
                "geo_type": "lad",
                "value": str(int(round(value))),
                "unit": "people_aged_0_15",
                "source_id": "ons_mye",
            }
        )
    _write_csv(CANONICAL / "mye_children_lad.csv", rows)
    people_rows = []
    for (lad, name, year), value in sorted(people.items()):
        people_rows.append(
            {
                "series_id": "mye_people",
                "period_label": f"mid-{year}",
                "ye_march": str(year + 1),
                "geo_code": lad,
                "geo_name": name,
                "geo_type": "lad",
                "value": str(int(round(value))),
                "unit": "people",
                "source_id": "ons_mye",
            }
        )
    _write_csv(CANONICAL / "mye_people_lad.csv", people_rows)
    return rows


def extract_census_birthplace(path: Path | None = None) -> list[dict]:
    path = path or RAW / "census-ts012-ltla.csv"
    uk: dict[str, float] = defaultdict(float)
    total: dict[str, float] = defaultdict(float)
    names: dict[str, str] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            lad = row["Lower tier local authorities Code"]
            name = row["Lower tier local authorities"]
            cat = row["Country of birth (60 categories)"]
            if cat == "Does not apply":
                continue
            try:
                n = float(row["Observation"])
            except (TypeError, ValueError):
                continue
            names[lad] = name
            total[lad] += n
            if cat.startswith(UK_BIRTH_PREFIX):
                uk[lad] += n
    rows = []
    for lad, name in sorted(names.items()):
        outside = total[lad] - uk[lad]
        rows.append(
            {
                "series_id": "census_born_outside_uk",
                "period_label": "Census Day 2021",
                "ye_march": "2021",
                "geo_code": lad,
                "geo_name": name,
                "geo_type": "lad",
                "value": str(int(round(outside))),
                "unit": "usual_residents",
                "source_id": "census_ts012",
            }
        )
        rows.append(
            {
                "series_id": "census_usual_residents",
                "period_label": "Census Day 2021",
                "ye_march": "2021",
                "geo_code": lad,
                "geo_name": name,
                "geo_type": "lad",
                "value": str(int(round(total[lad]))),
                "unit": "usual_residents",
                "source_id": "census_ts012",
            }
        )
    _write_csv(CANONICAL / "census_birthplace_lad.csv", rows)
    return rows


OVERCROWD_CATS = {
    "Occupancy rating of bedrooms: -1",
    "Occupancy rating of bedrooms: -2 or less",
}


def extract_census_occupancy(path: Path | None = None) -> list[dict]:
    path = path or RAW / "census-ts052-ltla.csv"
    crowded: dict[str, float] = defaultdict(float)
    total: dict[str, float] = defaultdict(float)
    names: dict[str, str] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            lad = row["Lower tier local authorities Code"]
            name = row["Lower tier local authorities"]
            cat = row["Occupancy rating for bedrooms (6 categories)"]
            if cat == "Does not apply":
                continue
            try:
                n = float(row["Observation"])
            except (TypeError, ValueError):
                continue
            names[lad] = name
            total[lad] += n
            if cat in OVERCROWD_CATS:
                crowded[lad] += n
    rows = []
    for lad, name in sorted(names.items()):
        households = total[lad]
        n = crowded[lad]
        rows.append(
            {
                "series_id": "census_overcrowded_households",
                "period_label": "Census Day 2021",
                "ye_march": "2021",
                "geo_code": lad,
                "geo_name": name,
                "geo_type": "lad",
                "value": str(int(round(n))),
                "unit": "households",
                "source_id": "census_ts052",
            }
        )
        rows.append(
            {
                "series_id": "census_households",
                "period_label": "Census Day 2021",
                "ye_march": "2021",
                "geo_code": lad,
                "geo_name": name,
                "geo_type": "lad",
                "value": str(int(round(households))),
                "unit": "households",
                "source_id": "census_ts052",
            }
        )
        if households:
            rows.append(
                {
                    "series_id": "census_overcrowd_share",
                    "period_label": "Census Day 2021",
                    "ye_march": "2021",
                    "geo_code": lad,
                    "geo_name": name,
                    "geo_type": "lad",
                    "value": str(round(100.0 * n / households, 1)),
                    "unit": "percent",
                    "source_id": "census_ts052",
                }
            )
    _write_csv(CANONICAL / "census_occupancy_lad.csv", rows)
    return rows


def _cin_number(raw: str) -> float | None:
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def extract_cin(path: Path | None = None) -> list[dict]:
    path = path or RAW / "dfe-cin-assessment-factors.zip"
    wanted = {"Sexual abuse (any)": "dfe_cin_sexual_abuse", "Child sexual exploitation": "dfe_cin_cse"}
    rows = []
    with zipfile.ZipFile(path) as zf:
        with zf.open("data/a1_assessment_factors_2016_to_2025.csv") as handle:
            reader = csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8-sig", newline=""))
            for row in reader:
                series_id = wanted.get(row["assessment_factor"])
                if not series_id:
                    continue
                if row["geographic_level"] != "National":
                    continue
                value = _cin_number(row["child_count"])
                if value is None:
                    continue
                year = row["time_period"]
                rows.append(
                    {
                        "series_id": series_id,
                        "period_label": f"YE Mar {year}",
                        "ye_march": year,
                        "geo_code": row["country_code"] or "E92000001",
                        "geo_name": "England",
                        "geo_type": "country",
                        "value": str(int(round(value))),
                        "unit": "children_assessed_with_factor",
                        "source_id": "dfe_cin",
                    }
                )
        with zf.open("data/c1_child_protection_plans_initial_categories_of_abuse.csv") as handle:
            reader = csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8-sig", newline=""))
            for row in reader:
                if row["geographic_level"] != "National":
                    continue
                if row["cpp_group"] != "All children starting CPPs during the year":
                    continue
                if row["initial_category_abuse"] != "Sexual abuse":
                    continue
                value = _cin_number(row["child_count"])
                if value is None:
                    continue
                year = row["time_period"]
                rows.append(
                    {
                        "series_id": "dfe_cpp_sexual",
                        "period_label": f"YE Mar {year}",
                        "ye_march": year,
                        "geo_code": row["country_code"] or "E92000001",
                        "geo_name": "England",
                        "geo_type": "country",
                        "value": str(int(round(value))),
                        "unit": "children_starting_cpp",
                        "source_id": "dfe_cin",
                    }
                )
    rows.sort(key=lambda r: (r["series_id"], r["ye_march"]))
    _write_csv(CANONICAL / "dfe_cin_ew.csv", rows)
    return rows


def extract_places() -> None:
    extract_lookup()
    extract_ctyua()
    extract_mye_children()
    extract_census_birthplace()
    extract_census_occupancy()
    extract_cin()
