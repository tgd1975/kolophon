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
  serienscan --> contracts
  serienscan --> core
  serienscan -- "Kataloganschlüsse" --> pipeline
  betrieb --> lokal
  betrieb -. "ruft nur Programme auf" .-> server
  betrieb -. "ruft nur Programme auf" .-> pipeline
  zwilling -- "liest Tabellen und Bilder" --> pipeline
  zwilling --> core
  core --> contracts
```

| Baustein | Verantwortung | Technik |
| --- | --- | --- |
| `contracts` | API-Beschreibung, Ereignisse, Schema der KI-Antworten | OpenAPI, JSON Schema |
| `core` | Buch, Ausgabe, Exemplar, Standort, Dubletten, Verkaufsweg | Python ohne Databricks |
| `pipeline` | Bronze, Silber, Gold, Reports | Databricks Jobs, Python, SQL |
| `server` | API der Databricks App für Erfassung und Verkauf | FastAPI, PostgreSQL |
| `synology` | natives DSM-Paket: API der Bibliothek, Abgleich in Intervallen | Go, SQLite |
| `apps` | Erfassungs-App, Bibliotheks-App und gemeinsame Module | Kotlin, Jetpack Compose |
| `serienscan` | Bücher mit der Webcam nacheinander scannen; spricht mit dem Server nur über den Vertrag | Python, OpenCV, RapidOCR, FastAPI als Seite auf 127.0.0.1 |
| `zwilling` | Lebenslauf je Buch ansehen, Trainingsdaten ausgeben; liest nur. Folgt mit [#112](https://github.com/tgd1975/kolophon/issues/112) und [#113](https://github.com/tgd1975/kolophon/issues/113) | Python |
| `betrieb` | Umgebung und Server am eigenen Rechner als Dienste, Wechsel des Programmstands | Python, systemd |

`betrieb` importiert nur `lokal`. Server, Pipeline und Sicherung kennt es allein über ihre Befehle in der Programmkopie, und kein Baustein kennt `betrieb`.

`serienscan` nimmt aus `pipeline` allein die Kataloganschlüsse, ohne Spark. Den Anschluss an die Zeitschriftendatenbank, für den Namen zur ISSN, hat es selbst. Die Zuordnung eines Scans zu einem Buch liegt in `core`. Mit `--alles` startet es `lokal` und `server` über deren Befehle; es bindet sie nicht ein.

### Austauschbare Anschlüsse

| Anschluss | Erste Umsetzung | Später möglich |
| --- | --- | --- |
| Bildmodell | Mistral Large 4 | lokales Modell am Heimserver |
| Buchkatalog | DNB, K10plus, BnF, FantLab, Open Library | SBN, Google Books, Quellen für Spanisch |
| Bildspeicher | Ordner am Rechner (Phase 1), Databricks-Volume (Phase 2) | NAS-Ordner |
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
  lokal/        lokale Umgebung: Container, Start, Skript für den Testkasten
  pilot/        Werkzeug für den Pilot: einlesen, von Hand prüfen, auswerten
  zwilling/     digitaler Zwilling: Lebenslauf je Buch, Trainingsdaten
  sicherung/    Export und Import einer Sammlung als verschlüsselte Datei
  betrieb/      Dauerbetrieb am eigenen Rechner: Dienste aus eigener Programmkopie
  serienscan/   Serien-Scan am Rechner: Bücher mit der Webcam nacheinander
  apps/         Android: erfassung, bibliothek, gemeinsam
  prompts/      je Aufgabe eine Datei mit Version
  config/       Schwellenwerte, Verkaufsregeln, Kataloge
  evals/        Auswertung der KI, ohne Fotos
  gestell/      Scan-Karton für die Webcam: Druckteile, Leuchtleiste, Anleitung
  docs/         Konzept, Entscheidungen, Betrieb
  .claude/      Regeln, Skills, Agents
  .githooks/    Schutz vor Fotos und Zugangsdaten
```

Fotos, Testbilder und Bestandsdaten liegen nie im Repository. Sie zeigen private Räume und Besitz.

## Lokale Umgebung

Phase 1 läuft ohne Databricks, aber mit denselben offenen Bausteinen. Alles, was sich unterscheidet, liegt in der Konfiguration oder hinter einem Anschluss. In `core/` und in den Pipeline-Schritten gibt es keine Abfrage wie „wenn lokal, dann“.

| In Databricks | Lokal | Unterschied |
| --- | --- | --- |
| Serverless-Rechenleistung | Apache Spark 4.1 als Java-Prozess aus dem Python-Paket `pyspark`, angesprochen über Spark Connect | keine Kontingente, andere Laufzeiten; höchstens 1,2 GB Treiberspeicher und 4 Kerne |
| Tabellen in Unity Catalog | [Unity Catalog](https://github.com/unitycatalog/unitycatalog) als Container mit Delta Lake, gleiche dreiteilige Namen; Delta und `catalogManaged` sind Vorgabe der Sitzung | Anmeldung abgeschaltet; `USING DELTA` bzw. `.using("delta")` in SQL und `writeTo` nötig; Delta nur als Tabelle, unter einem Pfad nicht lesbar; die Schnittstellen gelten laut Projekt noch nicht als stabil |
| Volume für Bilder | Ordner mit gleichem Aufbau, Wurzelpfad aus der Konfiguration | keine Rechteprüfung |
| Jobs | kleines Startprogramm, das dieselben Schritte in derselben Reihenfolge aufruft; der Server stößt es an | kein Zeitplan |
| Databricks App | dasselbe FastAPI-Programm als lokaler Prozess | Geräteschlüssel statt OAuth, kein 24-Stunden-Stopp. Einen Schalter „ohne Anmeldung“ gibt es nicht: Fehlt die Angabe, startet das Programm nicht |
| Lakebase (PostgreSQL) | PostgreSQL als Container | eigenes Passwort statt Databricks-Anmeldung |
| Geheimnisspeicher | Datei außerhalb des Repositorys | nur die Quelle |
| Dashboard | Kennzahlen als SQL-Abfragen, Ausgabe als Tabelle | Seiten entstehen erst in Phase 2 |

- **Versionen passend zum Ziel:** Das [Delta-Projekt](https://delta.io/blog/2026-07-03-unity-catalog-delta-api) beschreibt eine lokale Kombination aus Unity Catalog 0.5, Delta 4.3 und Paketen für Spark 4.1. Auf Spark 4.1 beruht auch [Databricks Runtime 18](https://docs.databricks.com/aws/en/release-notes/runtime/18). Deshalb ist die [Serverless-Umgebung](https://docs.databricks.com/aws/en/release-notes/serverless/environment-version/) auf Version 5 festgelegt (Python 3.12, Unterstützung bis Februar 2029), nicht auf die neuere Version 6. Dass Version 5 zu Runtime 18 gehört, ist aus der Versionsnummer geschlossen; der Zugriffstest prüft es.
- **Server:** Databricks Apps laufen ohne weitere Angabe mit [Python 3.11](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/system-env). Mit `uv` lässt sich 3.12 festlegen, damit Server und Pipeline dieselbe Version nutzen.
- **Nur was Serverless kann:** Laut [Dokumentation](https://docs.databricks.com/aws/en/compute/serverless/limitations) gibt es dort nur Spark Connect, keine RDDs, kein `checkpoint` und keine globalen temporären Views; Zwischenspeichern mit `cache` ist erst eine Vorschau. Spark Connect ist deshalb auch lokal Pflicht, die übrigen Aufrufe findet eine [statische Prüfung](../lokal/src/kolophon_lokal/serverless.py) über `pipeline/`. Zeitzone UTC und strenges SQL (ANSI) sind lokal gleich eingestellt.
- **KI in Tests:** Automatische Tests verwenden gespeicherte, künstliche Antworten. Mistral wird nur im Pilot, in der Auswertung und im echten Betrieb gefragt.
- **Erreichbarkeit:** Unity Catalog, PostgreSQL und Spark Connect sind nur am Rechner selbst erreichbar (`127.0.0.1`). Ein Test prüft die tatsächlich lauschenden Adressen. Spark Connect verlangt ein zufällig erzeugtes Token, PostgreSQL ein Passwort. Der Server von Unity Catalog lauscht von sich aus auf allen Adressen und kennt lokal keine Anmeldung; er läuft deshalb nur in einem Container in einem eigenen Netz, veröffentlicht an `127.0.0.1` (ab Docker 28 verlässlich). Jedes Programm am Rechner kann den Katalog lesen und ändern. Ins WLAN geht höchstens die API, und nur, wenn sie ausdrücklich so gestartet wird.
- **Handy:** Die Erfassungs-App spricht den Rechner bevorzugt per USB an, im WLAN nur verschlüsselt (HTTPS). Die Adresse ist eine Einstellung in der App, der Schlüssel gilt nur für diese Adresse. Auch lokal braucht jedes Gerät einen Schlüssel.
- **Daten:** Fotos, Tabellen und Datenbank liegen unter `data/` im Haupt-Ordner, das von Git ausgeschlossen ist, auch wenn aus einem Worktree gestartet wird. Tests und Entwicklung (`test`) haben dort einen eigenen Ordner, einen eigenen Katalog und eigene Ports, getrennt vom echten Bestand (`echt`). Passwort und Token entstehen beim ersten Start und liegen unter `~/.config/kolophon/`, Java-Pakete und Zwischendateien liegen unter `~/.cache/kolophon/`.
- **Sicherung:** Ab dem Pilot sind die Daten echt. Nach jedem Erfassungstag wird jede Sammlung mit dem [Werkzeug für Export und Import](../sicherung/README.md) als verschlüsselte Datei auf einen eigenen Datenträger gesichert, nicht auf das Synology. Vor dem ersten echten Kasten wird die Wiederherstellung einmal ausprobiert. Die eigenen Originalfotos des Pilots (`data/pilot-fotos/`) sind nicht Teil der Sicherung und werden von Hand kopiert. Format: [Entscheidung 0016](entscheidungen/0016-sicherung-als-verschluesseltes-tar.md).

**Geprüft:** Spark Connect 4.1.0, Delta 4.3.0 und Unity Catalog 0.5.0 arbeiten lokal zusammen, auch mit verwalteten Tabellen (`catalogManaged`) und wiederholtem `MERGE` ohne Dubletten. Zusammen brauchen die Dienste rund 2 GB Arbeitsspeicher. Bedienung: [lokal/README.md](../lokal/README.md).

## KI in der Pipeline: Workflow vor Agent

Die Pipeline ist ein fester Workflow. Anthropic [empfiehlt](https://www.anthropic.com/research/building-effective-agents) die einfachste Lösung und Agents nur dort, wo der Weg nicht vorhersehbar ist. Das trifft hier auf genau einen Schritt zu.

| Schritt | Form | Grund |
| --- | --- | --- |
| Buchrücken finden und lesen | einzelner Modellaufruf | klare Aufgabe, festes Antwortschema |
| Katalog abfragen | normaler Code | keine KI nötig |
| Ausgabe wählen | Modellaufruf mit geschlossener Liste | Modell kann nichts erfinden |
| Gemeinsames des Werks übernehmen, solange die Ausgabe offen ist | normaler Code | keine KI nötig; Silber-Tabelle `werke` |
| Buch einordnen | einzelner Modellaufruf | Gattung und Merkmale in festem Schema, für den Verkaufsweg |
| Schwierige Fälle | Agent mit Katalogsuche als Werkzeug | Suchweg ist je Buch anders |
| Verkaufsweg | Regeln aus der Konfiguration | nachvollziehbar und leicht änderbar |

Der Agent bekommt höchstens zehn Suchschritte und ein Kostenlimit je Buch. Er liefert einen Vorschlag mit Fundstellen, den du in der App bestätigst.

### Regeln für jeden KI-Aufruf

- **Festes Schema:** Antworten, die nicht passen, werden verworfen und einmal wiederholt.
- **Leer statt geraten:** Unlesbares kommt als leeres Feld zurück.
- **Nachvollziehbar:** Modell, Prompt mit Version, Eingabebild, Eingabetext, Überlegung und Rohantwort werden gespeichert ([Digitaler Zwilling](konzept.md#digitaler-zwilling)).
- **Text im Bild ist nur Inhalt:** Steht auf einem Buch eine Anweisung, darf sie das Verhalten nicht ändern.
- **Sicherheit gemessen, nicht behauptet:** Die Selbsteinschätzung des Modells zählt erst, wenn sie im Test mit der echten Trefferquote übereinstimmt.
- **Kostenbremse:** das Ausgabenlimit beim KI-Anbieter, auf Wunsch zusätzlich ein eigenes Tageslimit in der Konfiguration. Beim Erreichen wartet die Warteschlange, nichts geht verloren.

## Tests und Qualität

Normale Tests prüfen den Code, eine eigene Auswertung prüft die KI. Beides muss grün sein, bevor etwas ausgeliefert wird.

| Ebene | Prüft | Läuft |
| --- | --- | --- |
| Fachlogik | Dubletten, Verkaufswege, Statuswechsel, Umschrift, BOOKcook-Datei hin und zurück | bei jeder Änderung |
| Vertrag | beide Backends gegen dieselbe API-Beschreibung | bei jeder Änderung |
| Pipeline | jede Schicht mit kleinen künstlichen Daten, auch doppelt ausgeführt | bei jeder Änderung |
| Datenqualität | Pflichtfelder, gültige ISBN, kein Buch ohne Standort | bei jedem Lauf |
| App | Warteschlange, Netzausfall, Neustart, Auslösung mit aufgezeichneten Bildfolgen | bei jeder Änderung an der App |
| Gesamtlauf | ein Testkasten vom Foto bis zum Report | vor jeder Version |

### Auswertung der KI

1. Die 250 Bücher aus dem Pilot bilden den geprüften Vergleichsbestand, nach Sprachen aufgeteilt.
2. Jede Änderung an Prompt, Modell oder Bildzuschnitt läuft gegen diesen Bestand.
3. Gemessen werden je Sprache: richtige Titel, erfundene Titel, übersehene Bücher, Kosten je Buch.
4. Vorschlag für die Sperre: Sinkt eine Sprache um mehr als zwei Prozentpunkte, wird nicht ausgeliefert.
5. Korrekturen aus der App ergänzen den Bestand laufend, über die [Trainingsdaten der digitalen Zwillinge](konzept.md#lernen-aus-den-zwillingen). Ein Teil bleibt unberührt, damit nicht auf die Testfälle hin optimiert wird.

### Wann etwas fertig ist

- Abnahmekriterien erfüllt, Tests und Auswertung grün.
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
| Hooks | was ausnahmslos passieren muss | Commit und Push mit Zugangsdaten oder Fotos blockieren (`.githooks/`); mit dem ersten Code auch formatieren und prüfen nach jeder Änderung |

### Skills

| Skill | Ablauf |
| --- | --- |
| `api-aendern` | Vertrag ändern, Verträglichkeit prüfen, Server und App anpassen, Vertragstests |
| `prompt-aendern` | neue Version anlegen, Auswertung starten, Vergleich mit der alten Version berichten |
| `katalog-anbinden` | neuen Buchkatalog als Anschluss ergänzen, mit Testfällen und Abfragelimit |
| `pipeline-schritt` | neuen Schritt mit Schema, Wiederholbarkeit, Datenprüfung und Test anlegen |
| `entscheidung` | Architekturentscheidung mit Alternativen und Folgen festhalten |
| `version-ausliefern` | Prüfliste, Version, Änderungsprotokoll, Auslieferung, Rückweg |
| `konzept` | Idee einordnen, Dokumente stimmig halten, bis zur Freigabe nichts bauen |
| `entscheidungsrunde` | offene Fragen nummeriert vorlegen, Antworten auswerten und eintragen |
| `regie` | Stufe in Schritte teilen, Umsetzer beauftragen, prüfen lassen, zusammenführen |
| `pull-request` | Inhalt prüfen, committen, Pull Request anlegen, zusammenführen, aufräumen |

### Subagents

| Agent | Aufgabe | Rechte |
| --- | --- | --- |
| Architekturprüfer | Abhängigkeiten, Vertragstreue, unnötige Komplexität | nur lesen |
| Testprüfer | fehlende Fehlerfälle, Tests ohne Aussage | lesen, Tests ausführen |
| KI-Auswerter | Auswertung starten, Fehler je Sprache gruppieren | lesen, Auswertung ausführen |
| Sicherheitsprüfer | Zugangsdaten, Anmeldung, personenbezogene Daten | nur lesen |
| Konzeptprüfer | Widersprüche, Lücken und unbelegte Annahmen in Konzept und Entscheidungen | nur lesen |
| PR-Prüfer | Abnahmekriterien, Entscheidungen, Dokumentation | nur lesen |
| Umsetzer | ein Schritt mit Vertrag, Tests und Code | schreiben im eigenen Worktree, kein Push |

Die Prüfer arbeiten in eigenem Kontext und haben den Code nicht selbst geschrieben. Damit prüft nicht derselbe Verlauf seine eigene Arbeit.

### Ablauf je Funktion

1. **Aufgabe:** ein Issue mit Ziel und prüfbaren Abnahmekriterien.
2. **Plan:** Claude liest den betroffenen Code und legt einen Plan vor, du gibst ihn frei.
3. **Vertrag und Tests:** zuerst Schema und fehlschlagende Tests.
4. **Umsetzung:** kleine Commits auf einem kurzlebigen Branch.
5. **Prüfung:** passende Subagents, danach die automatischen Prüfungen.
6. **Zusammenführen:** Claude legt den Pull Request an und führt ihn selbst zusammen, sobald alle Prüfungen bestanden sind. Du bekommst das Ergebnis gemeldet.

Ohne deine ausdrückliche Freigabe passieren nie: Löschen von Daten, Datenbankmigration im echten Bestand, Auslieferung und Erhöhung von Kostenlimits.

## Auslieferung und Betrieb

### Auslieferung

- **Branches:** ein Hauptzweig, kurze Branches, Zusammenführen nur mit grünen Prüfungen.
- **Databricks:** Jobs, Tabellen und Dashboards stehen als Code im Repository und werden über [Declarative Automation Bundles](https://docs.databricks.com/aws/en/developers/best-practices) ausgeliefert. Notebooks dienen nur zum Ausprobieren.
- **Umgebungen:** Entwickelt wird lokal. Der Echtbetrieb läuft in Phase 1 ebenfalls lokal, ab Phase 2 in Databricks, immer mit getrennten Datenbeständen. Vor jeder Auslieferung läuft in Databricks ein Testkasten in einer eigenen Testsammlung. Eine dritte Umgebung lohnt sich für eine Person nicht.
- **Versionen:** Innerhalb von `v1` darf die API nur ergänzt werden. Das Backend meldet, welche App-Version es mindestens braucht.
- **Datenbank:** Jede Schemaänderung an der Datenbank des Servers ist eine nummerierte Migration, vorher läuft automatisch eine Sicherung: Sind Daten da, migriert nur [`kolophon-sicherung migrieren`](../sicherung/README.md#migration-der-datenbank). Fehlende freiwillige Spalten der Delta-Tabellen ergänzt nur `kolophon-pipeline anpassen --ausfuehren`; davor wird mit [`kolophon-sicherung sichern`](../sicherung/README.md) gesichert.

### Betrieb

- **Dauerbetrieb am eigenen Rechner (Phase 1):** Umgebung und Server sind Benutzerdienste von systemd und starten nach dem Anmelden. Sie laufen aus einer eigenen Programmkopie eines festen Commits von `main`, nicht aus dem Arbeitsordner; die Daten bleiben unter `data/`. Den Stand wechselt nur `kolophon-betrieb aktualisieren` oder `zurueck`, und nicht, solange eine Migration ansteht. Bedienung: [betrieb/README.md](../betrieb/README.md), Begründung: [Entscheidung 0019](entscheidungen/0019-dauerbetrieb-mit-benutzerdiensten.md).
- **Eine Kennung durchgehend:** Jede Aufnahme trägt vom Handy bis zum Report dieselbe Kennung. So ist auffindbar, wo ein Buch hängt.
- **Warnungen:** Warteschlange älter als eine Stunde, Abgleich zweimal fehlgeschlagen, eigenes Tageslimit fast erreicht (falls gesetzt). Der planmäßige Stopp der Databricks App ist kein Fehler, die Handy-App zeigt ihn nur an.
- **Sicherung:** Das NAS sichert Originale und Tabellen der Bibliothek. Eine Verkaufssammlung wird regelmäßig mit dem [Werkzeug für Export und Import](../sicherung/README.md) exportiert und auf einem eigenen Datenträger gesichert, nie auf dem NAS. Einmal im Quartal wird die Wiederherstellung wirklich ausprobiert.

### Sicherheit und Datenschutz

- **Zugangsdaten:** nie im Repository oder in der App, sondern im Geheimnisspeicher von Databricks und des NAS.
- **Geräte:** Jedes Handy hat einen eigenen Schlüssel, der sich einzeln sperren lässt.
- **Fotos:** Ortsdaten werden vor dem Hochladen entfernt. An Mistral gehen nur Regal- und Buchbilder, keine Namen.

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
| 11 | Jede Sammlung ist ein eigener Datensatz mit eigenem Gold-Layer | keine Vermischung, als Ganzes sicherbar und löschbar | gemeinsame Tabellen mit einer Spalte „Sammlung“ |
| 12 | Austausch mit BOOKcook über Dateien und Profile | keine dokumentierte Schnittstelle; Felder lassen sich dort umbenennen | direkter Zugriff auf die BOOKcook-Datenbank |
| 13 | Besondere Bücher sperren den Verkauf, bis ein Mensch entscheidet | ein verkauftes Buch kommt nicht zurück | Hinweis ohne Sperre, automatisches Einstufen durch Regeln oder KI |
| 14 | MVP zuerst lokal, dann Übertragung in die Cloud | schnell und ohne Kontingente entwickeln, derselbe Code im Ziel | gleich in der Cloud, Databricks Connect, lokal nur SQLite oder DuckDB |
| 15 | Server übergibt an die Pipeline über Dateien, zurück über Tabellen; vorerst kein schneller Weg | gleich in beiden Umgebungen, nur eine Stelle rechnet | schneller Weg im Server, Zugriff auf die Server-Datenbank, Server schreibt Bronze |
| 16 | Sicherung je Sammlung als eine verschlüsselte `tar`-Datei mit GnuPG | als Ganzes sicher und übertragbar, Veränderungen fallen vor dem Einspielen auf | `age`, ZIP mit Passwort, eigene Kryptografie |
| 17 | Serien-Scan als eigenes Programm am Rechner mit Webcam | sofort mit der vorhandenen Webcam, ohne App-Entwicklung | zuerst in der Erfassungs-App, ein Teil des Servers |
| 18 | Regalplan neben dem Standort: Beim Buch stehen Kasten und Fach, der Plan sagt, wo der Kasten steht | umbenennen und umstellen ändert kein Buch, alte Daten bleiben gültig | Wohnung und Regal im Standort, Plan ohne Bestätigung aus dem Foto, Plan als Tabelle der Pipeline |
| 19 | Dauerbetrieb am eigenen Rechner mit Benutzerdiensten aus eigener Programmkopie | läuft ohne Chat, und ein Zweigwechsel ändert am Betrieb nichts | aus dem Arbeitsordner starten, `uv run` im Dienst, Container, Systemdienste |
| 20 | Im Zweifel umgestellt: ein gleiches Buch an anderem Platz derselben Wohnung ist kein zweites | keine falschen Doppel nach dem Umräumen, Irrtümer lassen sich berichtigen | im Zweifel doppelt, immer fragen, Bildvergleich ohne Modell |
| 22 | Steht das Werk fest und ist nur die Ausgabe offen, gilt das Gemeinsame in einer eigenen Tabelle `werke` | Bücher haben Angaben, ohne dass jemand eine Ausgabe rät; keine Migration | Werk als Ausgabe ohne ISBN, neue Spalten in `exemplare`, wahrscheinlichste Ausgabe übernehmen |
| 23 | Digitaler Zwilling aus Belegen zusammengestellt; was fehlte, schreibt die Pipeline in neue Tabellen mit | keine doppelten Daten, keine Migration, gilt auch für alte Bücher | fertiger Lebenslauf als Tabelle, neue Spalten in `ki_antworten` |

## Risiken

| Risiko | Gegenmaßnahme | Klärt sich |
| --- | --- | --- |
| Free Edition erreicht Mistral oder Kataloge nicht | bezahlter Zugang oder ein Bildmodell, das Databricks selbst anbietet; sonst bleibt der Betrieb vorerst lokal | im Zugriffstest vorab |
| Lokal läuft es, in Databricks nicht | abgestimmte Versionen, nur Funktionen von Serverless, Zugriffstest vorab, Testkasten vor der Datenübernahme | zu Beginn von Phase 2 |
| Lokale Daten gehen vor der Übertragung verloren | ab dem Pilot jede Sammlung mit [`sicherung/`](../sicherung/README.md) auf eigenem Datenträger sichern | in Phase 1 |
| Trefferquote bei Kyrillisch oder alten Büchern zu niedrig | Buch-Scan statt Regalfoto, zweites Modell vergleichen | im Pilot |
| App wird nicht rechtzeitig fertig | normale Kamera und QR-Etiketten, Pipeline ohne App | nach dem Pilot |
| Zwei Backends verdoppeln den Aufwand | gemeinsamer Vertrag mit Tests, Plugin ohne Fachlogik, klare Aufteilung: Verkauf auf Databricks, Bibliothek auf Synology | in der Umsetzung |
| Umfang wächst über die Frist hinaus | Erfassung und Verkauf zuerst, Bibliothek danach | laufend |
| Prozessor oder DSM-Version des NAS ist zu alt für aktuelle Go-Programme | leeres Testpaket zuerst installieren; sonst Raspberry Pi als Server und NAS nur als Speicher | vor dem Bau des Plugins |
