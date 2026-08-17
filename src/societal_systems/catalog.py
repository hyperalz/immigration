from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "sources"
RAW = ROOT / "data" / "raw"
CANONICAL = ROOT / "data" / "canonical"
WEB_DATA = ROOT / "web" / "data"

USER_AGENT = "SocietalSystems/0.1 (research; local project)"
EXCLUDED_FORCES = {
    "action fraud",
    "cifas",
    "uk finance",
    "financial fraud action uk",
    "england",
    "wales",
    "england and wales",
    "total",
}


def norm_force(name: str) -> str:
    cleaned = re.sub(r"\(\)$", "", name).replace("&", "and")
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def load_yaml(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def catalog_sources() -> list[dict]:
    return load_yaml(SOURCES / "catalog.yaml")["sources"]


def offence_code_sets() -> dict[str, set[str]]:
    groups = load_yaml(SOURCES / "offence_groups.yaml")
    return {
        name: {item["code"] for item in spec["codes"]}
        for name, spec in groups.items()
        if isinstance(spec, dict) and "codes" in spec
    }


def _request(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def resolve_govuk_attachment(content_api: str, title_contains: str) -> str:
    payload = json.loads(_request(content_api).decode("utf-8"))
    for attachment in payload["details"]["attachments"]:
        title = attachment.get("title") or ""
        if title_contains in title:
            return attachment["url"]
    raise LookupError(f"No GOV.UK attachment matching {title_contains!r}")


def resolve_ons_current_xlsx(landing_page: str) -> str:
    html = _request(landing_page).decode("utf-8", "replace")
    hrefs = re.findall(r'href="(/file\?uri=/[^"]+\.xlsx)"', html)
    if not hrefs:
        raise LookupError(f"No xlsx on {landing_page}")
    return "https://www.ons.gov.uk" + hrefs[0]


def fetch_tnl_community_fund() -> None:
    dest = RAW / "tnl-grants"
    dest.mkdir(parents=True, exist_ok=True)
    registry = json.loads(_request("https://registry.threesixtygiving.org/data.json").decode("utf-8"))
    seen = set()
    for dataset in registry:
        pub = dataset.get("publisher") or {}
        name = pub.get("name") or ""
        if pub.get("prefix") != "360G-tnlcomfund" and "National Lottery Community Fund" not in name:
            continue
        for dist in dataset.get("distribution") or []:
            url = (dist.get("downloadURL") or "").split("#")[0]
            if not url or url in seen:
                continue
            seen.add(url)
            fname = Path(unquote(urlsplit(url).path)).name
            fname = re.sub(r"[^A-Za-z0-9._-]+", "_", fname)
            if not fname.lower().endswith(".xlsx"):
                fname += ".xlsx"
            path = dest / fname
            print(f"fetch tnl_community_fund_grants -> {path.name}")
            path.write_bytes(_request(url))


def fetch_active() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for source in catalog_sources():
        if source.get("status") != "active" or not source.get("local_name"):
            continue
        if source["id"] == "tnl_community_fund_grants":
            fetch_tnl_community_fund()
            continue
        url = source.get("known_url")
        if source.get("content_api") and source.get("attachment_title_contains"):
            try:
                url = resolve_govuk_attachment(
                    source["content_api"], source["attachment_title_contains"]
                )
            except Exception as exc:  # noqa: BLE001 — fall back to pinned URL
                print(f"GOV.UK resolve failed for {source['id']}: {exc}; using known_url")
        if source["id"] in {"ons_ltim", "csew_sexual", "ons_overcrowd_birth", "ons_pipr"}:
            try:
                url = resolve_ons_current_xlsx(source["landing_page"])
            except Exception as exc:  # noqa: BLE001
                print(f"ONS resolve failed for {source['id']}: {exc}; using known_url")
        dest = RAW / source["local_name"]
        print(f"fetch {source['id']} -> {dest.name}")
        dest.write_bytes(_request(url))
