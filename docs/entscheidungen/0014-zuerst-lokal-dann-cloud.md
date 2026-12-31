# 0014: Zuerst lokal, dann in die Cloud

**Status:** angenommen

## Ausgangslage

Zielsystem für Erfassung und Verkauf ist Databricks. Databricks selbst lässt sich nicht lokal installieren, wichtige Bestandteile sind aber offen: Spark, Delta Lake und Unity Catalog. Die kostenlose Version hat Kontingente und eingeschränkten Internetzugriff, das bremst beim Entwickeln.

## Entscheidung

- Das MVP entsteht in zwei Phasen: zuerst vollständig lokal, so nah wie möglich an Databricks, und nach bestandenem Funktionstest die Übertragung in die Cloud.
- Lokal und in der Cloud läuft derselbe Code. Unterschiede stehen nur in der Konfiguration und in den Anschlüssen.
- Was Databricks Serverless nicht kann, ist auch lokal nicht erlaubt.

Womit Databricks lokal nachgebildet wird, steht in der [Architektur](../architektur.md#lokale-umgebung).

## Verworfen

- **Gleich in der Cloud entwickeln:** Jeder Versuch verbraucht Kontingent, und ohne Netz steht die Arbeit.
- **Databricks Connect:** Der Code startet am eigenen Rechner, gerechnet wird aber auf Databricks. Das ist nicht lokal.
- **Lokal nur mit einer einfachen Datenbank, etwa SQLite oder DuckDB:** schneller eingerichtet, aber die Pipeline müsste für die Cloud umgeschrieben werden.

## Folgen

- Phase 1 braucht kein Databricks-Konto und funktioniert für sich allein.
- Spark und Unity Catalog lokal zu betreiben, ist für diese Datenmenge mehr Aufwand als nötig. Das ist der Preis für den einfachen Umstieg.
- Einiges zeigt sich erst in Phase 2: Anmeldung, Internetzugriff, Kontingente, Dashboards. Ein kurzer Zugriffstest vorab verringert das Risiko.
- Lokal erfasste Daten müssen vollständig und unverändert übernommen werden. Das Werkzeug dafür entsteht schon in Phase 1.
