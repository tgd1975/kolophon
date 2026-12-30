# 0009: Zwei Apps mit gemeinsamen Modulen

**Status:** vorgeschlagen

## Ausgangslage

Massenerfassung ist ein technisches Werkzeug für eine Person. Die Bibliothek nutzen mehrere Menschen über Jahre.

## Entscheidung

- **Erfassungs-App:** Kasten, Regalfoto, Buch-Automatik, Prüfen, Verkauf, Inventur.
- **Bibliotheks-App:** Katalog, Regalansicht, Leseliste, einfacher Buch-Scan.

Kamera, Barcode, API-Zugriff und Gestaltung sind gemeinsame Module.

## Verworfen

Eine App für alles: Die Bibliothek würde unnötig kompliziert und müsste jede Änderung an der Erfassung mitmachen.

## Folgen

- Zwei Apps müssen gebaut und verteilt werden.
- Die Erfassungs-App kommt zuerst.
