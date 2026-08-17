from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

NS_TABLE = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
NS_TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
NS_OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
NS_XLSX = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _ods_cell_text(cell: ET.Element) -> str:
    value = cell.get(NS_OFFICE + "value")
    if value is not None:
        return value
    parts = [t.text or "" for t in cell.iter(NS_TEXT + "p")]
    return " ".join(p for p in parts if p).strip()


def iter_ods_sheet_rows(
    path: Path,
    sheet_names: set[str] | None = None,
    stop_after: str | None = None,
):
    """Yield (sheet_name, row_index, cells) for ODS tables.

    Unwanted sheets are skipped without building cell text. If stop_after is set,
    iteration ends when that table closes.
    """
    with zipfile.ZipFile(path) as zf:
        with zf.open("content.xml") as handle:
            sheet = None
            keep = False
            row_i = 0
            cells: list[str] = []
            in_cell = False
            for event, elem in ET.iterparse(handle, events=("start", "end")):
                tag = elem.tag
                if event == "start" and tag == NS_TABLE + "table":
                    sheet = elem.get(NS_TABLE + "name")
                    keep = sheet_names is None or sheet in sheet_names
                    row_i = 0
                    continue
                if event == "start" and tag == NS_TABLE + "table-row" and keep:
                    cells = []
                    continue
                if event == "start" and tag == NS_TABLE + "table-cell" and keep:
                    in_cell = True
                    continue
                if event == "end" and tag == NS_TABLE + "table-cell":
                    if keep and in_cell:
                        repeated = int(elem.get(NS_TABLE + "number-columns-repeated") or 1)
                        text = _ods_cell_text(elem)
                        if repeated > 32:
                            repeated = 1 if text else 0
                        cells.extend([text] * repeated)
                        in_cell = False
                    elem.clear()
                    continue
                if event == "end" and tag == NS_TABLE + "table-row":
                    if keep:
                        yield sheet, row_i, cells
                        row_i += 1
                        cells = []
                    elem.clear()
                    continue
                if event == "end" and tag == NS_TABLE + "table":
                    done = stop_after is not None and sheet == stop_after
                    sheet = None
                    keep = False
                    elem.clear()
                    if done:
                        return
                    continue
                if event == "end" and not keep:
                    elem.clear()


def _col_row(ref: str) -> tuple[str, int]:
    match = re.match(r"([A-Z]+)(\d+)", ref)
    if not match:
        raise ValueError(ref)
    return match.group(1), int(match.group(2))


def xlsx_sheet_names(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as zf:
        workbook = ET.fromstring(zf.read("xl/workbook.xml"))
        return [sheet.get("name") or "" for sheet in workbook.findall(f"{NS_XLSX}sheets/{NS_XLSX}sheet")]


def _xlsx_shared_and_target(zf: zipfile.ZipFile, sheet_name: str) -> tuple[list[str], str]:
    shared: list[str] = []
    if "xl/sharedStrings.xml" in zf.namelist():
        root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
        for si in root.findall(f"{NS_XLSX}si"):
            shared.append("".join(t.text or "" for t in si.iter(NS_XLSX + "t")))
    workbook = ET.fromstring(zf.read("xl/workbook.xml"))
    rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
    rid_to_target = {}
    for rel in rels:
        rid = rel.get(NS_REL + "id") or rel.get("Id")
        if rid:
            rid_to_target[rid] = rel.get("Target")
    target = None
    for sheet in workbook.findall(f"{NS_XLSX}sheets/{NS_XLSX}sheet"):
        if sheet.get("name") == sheet_name:
            rid = sheet.get(NS_REL + "id")
            target = rid_to_target[rid]
            if not target.startswith("xl/"):
                target = "xl/" + target.lstrip("/")
            break
    if not target:
        raise KeyError(sheet_name)
    return shared, target


def _cell_value(elem: ET.Element, shared: list[str]) -> str | None:
    value_el = elem.find(NS_XLSX + "v")
    if value_el is None or value_el.text is None:
        return None
    value = value_el.text
    if elem.get("t") == "s":
        return shared[int(value)]
    return value


def iter_xlsx_rows(path: Path, sheet_name: str):
    """Yield (1-based row number, sparse {column_letter: value}) in sheet order."""
    with zipfile.ZipFile(path) as zf:
        shared, target = _xlsx_shared_and_target(zf, sheet_name)
        current_row: int | None = None
        cells: dict[str, str] = {}
        with zf.open(target) as handle:
            for _event, elem in ET.iterparse(handle, events=("end",)):
                if elem.tag != NS_XLSX + "c":
                    continue
                ref = elem.get("r")
                if not ref:
                    elem.clear()
                    continue
                col, row = _col_row(ref)
                value = _cell_value(elem, shared)
                elem.clear()
                if value is None:
                    continue
                if current_row is None:
                    current_row = row
                if row != current_row:
                    yield current_row, cells
                    cells = {}
                    current_row = row
                cells[col] = value
        if current_row is not None:
            yield current_row, cells


def iter_xlsx_records(path: Path, sheet_name: str):
    """Yield dicts keyed by the first row that looks like a header (has 'Quarter' or ≥4 fields)."""
    header = None
    for _row_i, cells in iter_xlsx_rows(path, sheet_name):
        if header is None:
            values = [v.strip() for v in cells.values() if v and str(v).strip()]
            if "Quarter" in values or len(values) >= 4:
                header = dict(cells)
            continue
        yield {header[col]: cells.get(col, "") for col in header}


def read_xlsx_sheet(path: Path, sheet_name: str) -> list[dict[str, str]]:
    """Return sparse rows as {column_letter: value} dicts, 1-indexed by list position."""
    with zipfile.ZipFile(path) as zf:
        shared, target = _xlsx_shared_and_target(zf, sheet_name)
        root = ET.fromstring(zf.read(target))
        rows: dict[int, dict[str, str]] = {}
        for cell in root.findall(f".//{NS_XLSX}c"):
            ref = cell.get("r")
            if not ref:
                continue
            col, row = _col_row(ref)
            value = _cell_value(cell, shared)
            if value is None:
                continue
            rows.setdefault(row, {})[col] = value
        return [rows[i] for i in sorted(rows)]


def dump_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
