# 0002: Fachlogik ohne Plattform

**Status:** vorgeschlagen

## Ausgangslage

Die Datenmenge ist klein. Databricks ist technisch nicht zwingend, und ein späterer Betrieb auf eigener Hardware soll möglich bleiben.

## Entscheidung

Regeln zu Büchern, Ausgaben, Dubletten und Verkaufswegen liegen als reines Python in `core/`. Databricks, Mistral und die Buchkataloge hängen über Anschlüsse daran.

## Verworfen

Logik in Databricks-Notebooks: schwer zu testen und an die Plattform gebunden.

## Folgen

- Fachlogik lässt sich ohne Databricks testen.
- Etwas mehr Aufwand für die Anschlüsse.
