# 0011: Jede Sammlung ist ein eigener Datensatz mit eigenem Gold-Layer

**Status:** vorgeschlagen

## Ausgangslage

Eine Sammlung wird aufgelöst, eine andere dauerhaft geführt. Beide haben fachlich nichts miteinander zu tun, nutzen aber dieselben Programme.

## Entscheidung

- Jede Sammlung hat in Databricks ein eigenes Schema und einen eigenen Bildspeicher.
- Bronze und Silber sind gleich aufgebaut. Gold richtet sich nach dem Zweck: Verkaufsanalyse oder Bibliothek.
- Auf das Synology geht nur die Bibliothek, nie eine Verkaufssammlung.
- Suche, Dubletten, Inventur, Kennzahlen und Änderungsnummern gelten je Sammlung.
- Jeder Zugangsschlüssel gilt für genau eine Sammlung.
- Gemeinsam sind nur Code, Konfiguration und Prompts.

## Verworfen

Gemeinsame Tabellen mit einer Spalte für die Sammlung: Eine vergessene Bedingung würde Daten vermischen, und das Löschen einer Sammlung wäre fehleranfällig.

## Folgen

- Eine Sammlung lässt sich als Ganzes sichern oder löschen.
- Aus einer Sammlung zum Auflösen gelangt nichts in die Bibliothek.
- Buchdaten werden bei gleichen Büchern mehrfach abgefragt und gespeichert.
- Migrationen laufen je Sammlung.
