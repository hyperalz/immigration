# Societal Systems

Official statistics, from central releases down to local geographies, aligned so they can be compared without being forced into a story.

v1 plots official sources on a year-ending-March axis, then a local layer:

1. Police-recorded **child sexual offences** (identifiable contact codes) in England and Wales — Home Office.
2. Long-term **net migration** for the United Kingdom — ONS.
3. **Prison population** on 31 March (total, sentenced sexual offences, foreign nationals) — Ministry of Justice. The March snapshots in these files start in 2016.
4. **Children in need** assessed with sexual abuse as a factor, plus child sexual exploitation as a separate factor, and children starting a child protection plan whose initial category is sexual abuse — Department for Education (England).
5. **Crime Survey** sexual-assault prevalence among adults 16–59 — ONS (England and Wales). Not children.
6. **Legal visa grants** (entry clearance excluding visitors and transit) and **detected illegal entry** — Home Office (UK). Visas are not net migration; detections are not an unauthorised-population stock.
7. Police force **rates** — the same CSA contact codes, divided by ONS children aged 0–15, after the LAD→CSP→PFA lookup. Census 2021 country of birth sits beside the rate as a stock, not a flow.

They share a year-ending-March axis. They do not share a country, a denominator, or a causal claim. The page says that in the same register as the numbers.

## Run

```bash
python3 -m pip install PyYAML
PYTHONPATH=src python3 -m societal_systems build
python3 -m http.server 8000 --directory web
```

Open http://localhost:8000

`build` fetches the active files if they are missing, extracts the series, and writes `data/canonical/aligned.json` plus `web/data/aligned.json`.

## Layout

| Path | What it is |
| --- | --- |
| `sources/` | URLs. Only `status: active` is fetched. The rest is the queue toward local data. |
| `methodology/` | Why a join is allowed, and why a correlation is not a cause. |
| `src/societal_systems/` | Fetch, extract, align. |
| `web/` | Z-score heatmap, year-to-year change panels, force-level rates, association table, and the caveats on the same page. |

## Credibility rules (short)

- Recorded crime is recording, not prevalence.
- Align time, place, unit, and definition before plotting.
- Keep known statistical breaks visible.
- Report year-on-year association, not just the correlation of two trends.
- Do not roll local authority immigration onto police-force crime until the ONS geography lookup is applied.

That lookup, Census country of birth, and community-safety-partnership crime files are already listed in `sources/catalog.yaml` as `queued`.
