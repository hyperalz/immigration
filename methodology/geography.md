# Geography

v1 is national because that is the smallest honest join between these two files.

| Series | Geography |
| --- | --- |
| Police-recorded child sexual offences | England and Wales, plus British Transport Police in the national total |
| Long-term net migration | United Kingdom |

Scotland and Northern Ireland crime recording are different systems. They are not padded onto the Home Office file.

The next congruent step is police force area: roll Census or population data from local authorities to forces with the ONS LAD → CSP → PFA lookup.

v1 does that join. Contact CSA from the Home Office PFA file is divided by ONS mid-year population aged 0–15 (mid-year Y for year ending March Y+1). Census 2021 country of birth is rolled the same way and shown as a **2021 stock**, not as that year’s migration.

British Transport Police has no resident child population in this lookup and is omitted from rates.

Local authority codes move. The April 2025 lookup recodes some 2023 authorities (Barnsley, Sheffield) and Cumbria’s 2021 districts no longer exist. v1 therefore joins on GSS code first, then authority name, then the Home Office CSP-to-force table. Unmatched rows are dropped and counted.
