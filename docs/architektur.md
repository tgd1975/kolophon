# Architektur und Engineering

Dieser Teil legt fest, wie das System gebaut, getestet und betrieben wird. Was es tut, steht im [Konzept](konzept.md).

## Leitprinzipien

1. **Vertrag zuerst:** API, Ereignisse und KI-Antworten sind als Schema festgelegt, bevor Code entsteht.
2. **Fachlogik ohne Plattform:** Regeln zu Büchern, Dubletten und Verkaufswegen kennen weder Databricks noch Synology noch Android.
3. **Jeder Schritt wiederholbar:** Ein zweiter Lauf mit denselben Eingaben ändert nichts und erzeugt keine Dubletten.
4. **Rohdaten bleiben unverändert:** Fotos und KI-Antworten werden nur ergänzt, nie überschrieben.
5. **KI schlägt vor, Regeln und Menschen entscheiden:** Eine KI-Antwort löst nie direkt einen Verkauf oder eine Löschung aus.
6. **Code, Konfiguration und Daten getrennt:** Schwellenwerte, Prompts und Verkaufsregeln liegen in eigenen Dateien.
7. **So wenig Teile wie möglich:** eine Pipeline und je Backend ein einziges Programm. Keine Microservices für ein Projekt dieser Größe.

## Architektur

Im Kern steht die Fachlogik, außen liegen austauschbare Anschlüsse (Ports and Adapters). Dadurch lassen sich Mistral, Kataloge oder Databricks ersetzen, ohne Regeln neu zu schreiben.

```mermaid
flowchart TB
  apps --> contracts
  pipeline --> core
  server --> core
  synology --> contracts
  core --> contracts
```

| Baustein | Verantwortung | Technik |
| --- | --- | --- |
| `contracts` | API-Beschreibung, Ereignisse, Schema der KI-Antworten | OpenAPI, JSON Schema |
| `core` | Buch, Ausgabe, Exemplar, Standort, Dubletten, Verkaufsweg | Python ohne Databricks |
| `pipeline` | Bronze, Silber, Gold, Reports | Databricks Jobs, Python, SQL |
| `server` | API der Databricks App für Erfassung und Verkauf, schneller Weg | FastAPI; PostgreSQL nur für Betriebsdaten |
| `synology` | natives DSM-Paket: API der Bibliothek, Abgleich in Intervallen | Go, SQLite |
| `apps` | Erfassungs-App, Bibliotheks-App und gemeinsame Module | Kotlin, Jetpack Compose |

### Austauschbare Anschlüsse

| Anschluss | Erste Umsetzung | Später möglich |
| --- | --- | --- |
| Rücken finden | eigenes Erkennungsmodell, am Handy und in der Pipeline | Mistral als Ersatz, besseres Modell |
| Bildmodell zum Lesen | Mistral Large 4 | lokales Modell am Heimserver |
| Buchkatalog | DNB, BnF, SBN, Open Library | Quellen für Russisch und Spanisch |
| Bildspeicher | Databricks-Volume | NAS-Ordner |
| Ankäufer | Liste für Sell4More | direkte Schnittstelle, falls es eine gibt |

### App

- **Schichten:** Oberfläche, Fachlogik und Daten getrennt. Der Zustand fließt nur in eine Richtung.
- **Lokale Datenbank als Quelle:** Die Oberfläche liest nur vom Handy. Netzwerk und Abgleich laufen im Hintergrund.
- **Module je Funktion:** Kamera, Buch-Scan, Prüfung, Verkauf, Katalog und Regalansicht sind getrennt. Jede der beiden Apps setzt sich nur aus den Modulen zusammen, die sie braucht.

### Repository

Ein gemeinsames Repository, [tgd1975/kolophon](https://github.com/tgd1975/kolophon), weil Vertrag, Server, Pipeline und App zusammen geändert werden.

```
kolophon/
  contracts/    API, Ereignisse, Schemas
  core/         Fachlogik und ihre Tests
  pipeline/     Jobs, SQL, Dashboards, Bundle
  server/       API und Datenbankmigrationen
  synology/     DSM-Paket
  apps/         Android: erfassung, bibliothek, gemeinsam
  prompts/      je Aufgabe eine Datei mit Version
  config/       Schwellenwerte, Verkaufsregeln, Kataloge
  evals/        Auswertung der KI, ohne Fotos
  docs/         Konzept, Entscheidungen, Betrieb
  .claude/      Regeln, Skills, Agents
```

Fotos, Testbilder und Bestandsdaten liegen nie im Repository. Sie zeigen private Räume und Besitz.

## KI in der Pipeline: Workflow vor Agent

Die Pipeline ist ein fester Workflow. Anthropic [empfiehlt](https://www.anthropic.com/research/building-effective-agents) die einfachste Lösung und Agents nur dort, wo der Weg nicht vorhersehbar ist. Das trifft hier auf genau einen Schritt zu.

| Schritt | Form | Grund |
| --- | --- | --- |
| Buchrücken finden | eigenes Erkennungsmodell, kein Sprachmodell | genaue Rahmen, schnell, ohne Kosten je Aufruf |
| Buchrücken lesen | einzelner Modellaufruf | klare Aufgabe, festes Antwortschema |
| Katalog abfragen | normaler Code | keine KI nötig |
| Ausgabe wählen | Modellaufruf mit geschlossener Liste | Modell kann nichts erfinden |
| Schwierige Fälle | Agent mit Katalogsuche als Werkzeug | Suchweg ist je Buch anders |
| Verkaufsweg | Regeln aus der Konfiguration | nachvollziehbar und leicht änderbar |

Der Agent bekommt höchstens zehn Suchschritte und ein Kostenlimit je Buch. Er liefert einen Vorschlag mit Fundstellen, den du in der App bestätigst.

### Regeln für jeden KI-Aufruf

- **Festes Schema:** Antworten, die nicht passen, werden verworfen und einmal wiederholt.
- **Leer statt geraten:** Unlesbares kommt als leeres Feld zurück.
- **Nachvollziehbar:** Modell, Prompt-Version, Eingabebild und Rohantwort werden gespeichert.
- **Einmal fragen:** Liegt zu Bild, Modell und Prompt-Version schon eine Antwort vor, wird sie verwendet. Neu gefragt wird nur, wenn sich eine der drei Angaben ändert.
- **Text im Bild ist nur Inhalt:** Steht auf einem Buch eine Anweisung, darf sie das Verhalten nicht ändern.
- **Sicherheit gemessen, nicht behauptet:** Die Selbsteinschätzung des Modells zählt erst, wenn sie im Test mit der echten Trefferquote übereinstimmt.
- **Kostenbremse:** Tageslimit in der Konfiguration. Beim Erreichen wartet die Warteschlange, nichts geht verloren.

## Tests und Qualität

Normale Tests prüfen den Code, eine eigene Auswertung prüft die KI. Beides muss grün sein, bevor etwas ausgeliefert wird.

| Ebene | Prüft | Läuft |
| --- | --- | --- |
| Fachlogik | Dubletten, Verkaufswege, Statuswechsel, Umschrift, BOOKcook-Datei hin und zurück | bei jeder Änderung |
| Vertrag | beide Backends gegen dieselbe API-Beschreibung | bei jeder Änderung |
| Pipeline | jede Schicht mit kleinen künstlichen Daten, auch doppelt ausgeführt | bei jeder Änderung |
| Datenqualität | Pflichtfelder, gültige ISBN, kein fotografiertes Buch ohne Standort, keine Entscheidung ohne Exemplar | bei jedem Lauf |
| App | Warteschlange, Netzausfall, Neustart, Auslösung mit aufgezeichneten Bildfolgen | bei jeder Änderung an der App |
| Gesamtlauf | ein Testkasten vom Foto bis zum Report | vor jeder Version |

### Auswertung der KI

1. Die Bücher aus dem Pilot bilden den Vergleichsbestand, nach Sprachen aufgeteilt. Bewertet wird automatisch über eine zweite Lesung und den Katalog; ein Mensch sieht nur Streitfälle. Die Quoten sind daher Schätzungen. Bis der Pilot gelaufen ist, dient der künstliche Bestand als Vergleich. Fotos und richtige Antworten liegen im Bildspeicher der Entwicklungsumgebung, nie im Repository. `evals/` enthält nur den Code und Ergebnisse als Zahlen je Sprache. Die Auswertung läuft daher in Databricks oder lokal, nicht in den Prüfungen auf GitHub.
2. Jede Änderung an Prompt, Modell oder Bildzuschnitt läuft gegen diesen Bestand.
3. Gemessen werden je Sprache: richtige Titel, erfundene Titel, übersehene Bücher, Kosten je Buch.
4. Vorschlag für die Sperre: Sinkt der Gesamtwert um mehr als zwei Prozentpunkte, wird nicht ausgeliefert. Je Sprache gilt das ab 50 Büchern; bei kleineren Gruppen sperrt jedes Buch, das vorher richtig war und jetzt falsch ist, bis es angesehen wurde.
5. Korrekturen aus der App ergänzen den Bestand laufend. Ein Teil bleibt unberührt, damit nicht auf die Testfälle hin optimiert wird.

### Wann etwas fertig ist

- Abnahmekriterien erfüllt und belegt, Tests und Auswertung grün.
- Jedes Abnahmekriterium ist durch mindestens einen automatischen Test gedeckt.
- Vertrag und Dokumentation angepasst, Entscheidung festgehalten, falls eine getroffen wurde.
- Fehlerfall und Rückweg bedacht, nicht nur der Normalfall.

## Entwicklung mit Skills, Agents und Workflows

Annahme: Entwickelt wird mit Claude Code. Jede Art von Anweisung hat [ihren Platz](https://claude.com/resources/articles/steering-claude-code-skills-hooks-rules-subagents-and-more):

| Mittel | Wofür | Hier |
| --- | --- | --- |
| `CLAUDE.md` | was immer gilt, unter 200 Zeilen | Aufbau, Befehle, Leitprinzipien; je Baustein eine eigene kurze Datei |
| Regeln | Vorgaben für bestimmte Dateien | `core` importiert kein Databricks, `app` spricht nur `contracts` |
| Skills | wiederkehrende Abläufe | siehe unten |
| Subagents | abgegrenzte Nebenaufgaben mit eigenem Kontext | siehe unten |
| Hooks | was ausnahmslos passieren muss | formatieren und prüfen nach jeder Änderung, Commit mit Zugangsdaten oder Fotos blockieren |

### Skills

| Skill | Ablauf |
| --- | --- |
| `api-aendern` | Vertrag ändern, Verträglichkeit prüfen, Server und App anpassen, Vertragstests |
| `prompt-aendern` | neue Version anlegen, Auswertung starten, Vergleich mit der alten Version berichten |
| `katalog-anbinden` | neuen Buchkatalog als Anschluss ergänzen, mit Testfällen und Abfragelimit |
| `pipeline-schritt` | neuen Schritt mit Schema, Wiederholbarkeit, Datenprüfung und Test anlegen |
| `entscheidung` | Architekturentscheidung mit Alternativen und Folgen festhalten |
| `version-ausliefern` | Prüfliste, Version, Änderungsprotokoll, Auslieferung, Rückweg |

### Subagents

| Agent | Aufgabe | Rechte |
| --- | --- | --- |
| Architekturprüfer | Abhängigkeiten, Vertragstreue, unnötige Komplexität | nur lesen |
| Testprüfer | fehlende Fehlerfälle, Tests ohne Aussage | lesen, Tests ausführen |
| KI-Auswerter | Auswertung starten, Fehler je Sprache gruppieren | lesen, Auswertung ausführen |
| Sicherheitsprüfer | Zugangsdaten, Anmeldung, personenbezogene Daten | nur lesen |

Die Prüfer arbeiten in eigenem Kontext und haben den Code nicht selbst geschrieben. Damit prüft nicht derselbe Verlauf seine eigene Arbeit. Das ist wichtig, weil kein Mensch den Code liest.

### Ablauf je Funktion

1. **Aufgabe:** Claude legt je Paket aus dem [Umsetzungsplan](umsetzungsplan.md) ein Issue mit Ziel und prüfbaren Abnahmekriterien an.
2. **Plan:** Claude liest den betroffenen Code und plant. Eine Freigabe je Paket gibt es nicht.
3. **Vertrag und Tests:** zuerst Schema und fehlschlagende Tests.
4. **Umsetzung:** kleine Commits auf einem kurzlebigen Branch.
5. **Prüfung des Codes:** Claude prüft selbst: Tests, Vertragstests, Auswertung der KI, passende Subagents. Erst wenn alles grün ist, geht es weiter.
6. **Nachweis und Abnahme:** Claude führt den Nachweis je Paket selbst aus und belegt ihn. Je Strang und Meilenstein gibt es einen Pull Request, der in Alltagssprache sagt, was jetzt geht. Du probierst aus, was du willst, und führst zusammen. Code liest du nicht.

Ohne deine ausdrückliche Freigabe passieren nie: Löschen von Daten, Datenbankmigration im echten Bestand, Auslieferung und Erhöhung von Kostenlimits.

## Auslieferung und Betrieb

### Auslieferung

- **Branches:** ein Hauptzweig, kurze Branches, Zusammenführen nur mit grünen Prüfungen.
- **Databricks:** Jobs, Tabellen und Dashboards stehen als Code im Repository und werden über [Declarative Automation Bundles](https://docs.databricks.com/aws/en/developers/best-practices) ausgeliefert. Notebooks dienen nur zum Ausprobieren.
- **Umgebungen:** Entwicklung und Echtbetrieb mit getrennten Datenbeständen. Eine dritte Umgebung lohnt sich für eine Person nicht.
- **Versionen:** Innerhalb von `v1` darf die API nur ergänzt werden. Das Backend meldet, welche App-Version es mindestens braucht.
- **Datenbank:** Jede Schemaänderung ist eine nummerierte Migration, vorher läuft automatisch eine Sicherung.

### Betrieb

- **Eine Kennung durchgehend:** Jede Aufnahme trägt vom Handy bis zum Report dieselbe Kennung. So ist auffindbar, wo ein Buch hängt.
- **Warnungen:** Warteschlange älter als eine Stunde, Abgleich zweimal fehlgeschlagen, Kostenlimit fast erreicht. Der planmäßige Stopp der Databricks App ist kein Fehler, die Handy-App zeigt ihn nur an.
- **Sicherung:** Das NAS sichert Originale und Tabellen. Notizen und Lesestatus, die es nur auf dem NAS gibt, gehen täglich in dessen eigene Datensicherung. Einmal im Quartal wird die Wiederherstellung wirklich ausprobiert.

### Sicherheit und Datenschutz

- **Zugangsdaten:** nie im Repository oder in der App, sondern im Geheimnisspeicher von Databricks und des NAS.
- **Geräte:** Jedes Handy hat einen eigenen Schlüssel, der sich einzeln sperren lässt.
- **Fotos:** Ortsdaten werden vor dem Hochladen entfernt. An Mistral gehen Regalfotos, Buchrücken, Einband und Impressum, und nur über ein Konto, bei dem das Training mit den eigenen Daten abgeschaltet ist. Zero Data Retention wird beantragt. Namen auf einem Einband oder im Impressum lassen sich nicht ausschließen.

## Architekturentscheidungen

Begründungen und Folgen stehen je Entscheidung in [entscheidungen/](entscheidungen/).

| Nr. | Entscheidung | Grund | Verworfen |
| --- | --- | --- | --- |
| 1 | Ein Repository | Vertrag und Bausteine ändern sich gemeinsam | getrennte Repositories |
| 2 | Fachlogik ohne Databricks | testbar, später lokal lauffähig | Logik in Notebooks |
| 3 | Eine API; Verkauf über Databricks, Bibliothek über Synology | Verkauf braucht kein NAS, Bibliothek läuft dauerhaft; App bleibt frei von Sonderfällen | eigene App-Anbindung je Backend |
| 4 | Lokale Datenbank am Handy als Quelle der Oberfläche | funktioniert ohne Netz | Abfrage bei jedem Aufruf |
| 5 | Änderungen als Ereignisse | doppelte Übertragung schadet nicht | Überschreiben ganzer Einträge |
| 6 | Fester Workflow, Agent nur für schwierige Fälle | vorhersehbar in Kosten und Ergebnis | Agent für alles |
| 7 | Einzelbilder lesen, kein Panorama | weniger zerrissene Schrift | vorher zusammensetzen |
| 8 | NAS holt Daten in Intervallen ab | keine Freigabe im Router nötig | Databricks schickt Daten |
| 9 | Zwei Apps mit gemeinsamen Modulen | Bibliothek bleibt einfach, Erfassung darf sich schnell ändern | eine App für alles |
| 10 | Natives DSM-Paket in Go mit SQLite | NAS unterstützt keine Container; ein Programm ohne weitere Abhängigkeiten | Container, Python auf dem NAS |
| 11 | Jede Sammlung ist ein eigener Datensatz mit eigenem Gold-Layer | keine Vermischung, als Ganzes löschbar | gemeinsame Tabellen mit einer Spalte „Sammlung“ |
| 12 | Austausch mit BOOKcook über Dateien und Profile | keine dokumentierte Schnittstelle; Felder lassen sich dort umbenennen | direkter Zugriff auf die BOOKcook-Datenbank |
| 13 | zurückgezogen: Liste besonderer Bücher mit Verkaufssperre | zu unscharf, um Regeln festzulegen | – |
| 14 | Ein Exemplar behält seine Kennung über jede Neuberechnung | Korrekturen, Entscheidungen und Notizen hängen daran | Kennung aus dem Inhalt berechnen, bei jedem Lauf neu anlegen |
| 15 | Menschliche Entscheidungen liegen in Silber, Gold ist nur abgeleitet | Gold bleibt neu berechenbar | Entscheidungen in den Gold-Tabellen |
| 16 | Databricks und Mistral sind als Plattform gesetzt | Vorgabe des Auftraggebers | Pipeline nur lokal, anderes Bildmodell |
| 17 | KI-Antworten werden je Bild, Modell und Prompt-Version nur einmal geholt | Schritte bleiben wiederholbar | bei jedem Lauf neu fragen |
| 18 | Buchrücken findet ein eigenes Erkennungsmodell, Mistral liest nur | genauere Rahmen, Rückmeldung am Handy, weniger Aufrufe | Rahmen von Mistral |

## Risiken

| Risiko | Gegenmaßnahme | Klärt sich |
| --- | --- | --- |
| Gebaut wird vor Zugriffstest und Pilot; eine Annahme hält nicht | Umbau nach den Tabellen im Umsetzungsplan; Anschlüsse halten ihn klein | sobald Zugänge und Fotos da sind |
| Free Edition erreicht Mistral oder Kataloge nicht | Mistral von außerhalb aufrufen, bezahlter Zugang oder ein Bildmodell, das Databricks selbst anbietet | im Zugriffstest |
| Anmeldung vom Handy, enger Zugang für das NAS oder PostgreSQL gehen in der Free Edition nicht | Upload direkt in den Bildspeicher, Betriebsdaten in Tabellen, bezahlter Zugang | vor dem Pilot |
| Ausrichten der Einzelbilder im Bulk-Modus ist zu ungenau | Regalfoto je Boden statt Abfahren | im Pilot |
| Trefferquote bei Kyrillisch oder alten Büchern zu niedrig | Buch-Scan statt Regalfoto, zweites Modell vergleichen | im Pilot |
| Tests am echten Gerät dauern länger als das Programmieren: Kamera, Auslösung, Upload im Hintergrund, NAS | Auslösung mit aufgezeichneten Bildfolgen testen; Pipeline läuft auch mit normaler Kamera und QR-Etiketten | in der Umsetzung |
| Parallel gebaute Teile passen beim Zusammenführen nicht | Vertrag als einzige Naht, dieselben Vertragstests gegen Attrappe, Server und Plugin, früh und oft zusammenführen | laufend |
| Zwei Backends verdoppeln den Aufwand | gemeinsamer Vertrag mit Tests, Plugin ohne Fachlogik, klare Aufteilung: Verkauf auf Databricks, Bibliothek auf Synology | in der Umsetzung |
| Kein Mensch liest den Code; Fehler, die kein Test abdeckt, bleiben unbemerkt | jedes Abnahmekriterium als Test, Testprüfer sucht Tests ohne Aussage, Gesamtlauf vor jeder Version, Belege je Paket | laufend |
| Prozessor oder DSM-Version des NAS ist zu alt für aktuelle Go-Programme | leeres Testpaket zuerst installieren; sonst Raspberry Pi als Server und NAS nur als Speicher | vor dem Bau des Plugins |
