# How this project stays credible

The point of Societal Systems is not to make two lines move together. It is to make two official series **comparable** without hiding what still does not match.

## 1. Name the object

Police-recorded child sexual abuse is a **recording** series. It rises when more offences are reported, when more historical offences are logged, when forces apply counting rules more fully, when online image offences are recorded, and when more abuse happens. Those are different things. The chart must not collapse them into “abuse went up”.

Long-term net migration is a **flow**: people arriving for 12 months or more, minus people leaving. It is not the stock of people born abroad, not “immigration from X”, and not a count of offenders.

## 2. Make series congruent before you compare them

Congruence here means four joins, each written down:

| Join | Rule in v1 |
| --- | --- |
| Time | Year ending 31 March. Crime financial years already end in March. ONS migration is sliced to YE March only. YE June is discarded, not interpolated. |
| Place | Crime is England and Wales. Migration is the United Kingdom. That mismatch stays visible. It is not “fixed” by pretending they are the same country. |
| Unit | Each heatmap row is one object with its own unit (offences, children, percent, grants, detections, prisoners). Z-scores compare unusual years, not unlike quantities. |
| Definition | Child sexual offences use Home Office codes that **name a child**. Codes that mix ages 13+ with adults are excluded. Obscene publications are held in a separate series because not all of them are images of children. CSEW is adult prevalence. Visa grants exclude visitors and transit. Illegal-entry figures are detections. |

If a future source cannot survive this table, it does not go on the chart. It stays in `sources/catalog.yaml` as `queued` until the join exists.

## 3. Do not read a trend as a cause

Two series that both rise will correlate. That number is usually a property of time, not of a mechanism. This project therefore reports:

- correlation of **levels** (easy to inflate)
- correlation of **year-on-year changes** (less misleading, still not a cause)

Neither estimate controls for recording-rule changes, age structure, urbanisation, online offending, or the fact that a large share of recorded CSAE involves children as suspects. A national overlay cannot tell you who offended, who was victimised, or whether migration changed either.

Local work, when it comes, has to survive the ecological fallacy: an area with more migrants and more recorded offences does not identify offenders. It identifies places.

## 4. Put breaks on the chart

v1 marks two known ruptures:

- **2014** — tighter crime recording in England and Wales.
- **2021** — ONS long-term migration method change (and pandemic disruption).

A line that steps at a known statistical break is not evidence of a social break.

## 5. Prefer official sources, and quote them

Every number on the page should be reconstructable from a file in `sources/catalog.yaml`. Secondary commentary (CSA Centre, VKPP) is used to choose offence groupings and to state caveats, not as a substitute for the underlying table.

ONS already warns that police-recorded sexual offences are a poor guide to trends in incidence because of recording and reporting change. That warning is part of the product, not a footnote to skip.
