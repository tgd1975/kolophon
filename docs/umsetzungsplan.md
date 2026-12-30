# Umsetzungsplan

Dieser Plan zerlegt das [Konzept](konzept.md) in Arbeitspakete. Wie gebaut und geprüft wird, steht in der [Architektur](architektur.md).

## So ist der Plan zu lesen

- **Ein Paket wird ein Issue.** Die Zeile „Abnahme“ nennt, was du ausprobierst. Code liest du nicht.
- **Den Code prüft Claude.** Jedes Abnahmekriterium bekommt mindestens einen automatischen Test. Die Zeile „Tests“ nennt die wichtigsten.
- **„Von dir“** nennt, was nur ein Mensch tun kann: Zugänge, Fotos, Geräte, Entscheidungen. Diese Schritte bestimmen die Dauer, nicht das Programmieren.
- **Reihenfolge:** Phasen bauen aufeinander auf. Innerhalb einer Phase sind Pakete ohne Pfeil unabhängig und können nebeneinander laufen.
- **Tore** sind Stellen, an denen ein Ergebnis über den weiteren Weg entscheidet. Dort wird nicht weitergebaut, bevor du entschieden hast.
- **Befehle** stehen hier keine. Sie kommen in die `CLAUDE.md`, sobald es sie gibt.

## Überblick

```mermaid
flowchart TB
  P0["0 Zugriffstest"] --> T1{"Tor 1<br/>Free Edition reicht?"}
  P1["1 Grundgerüst und Verträge"] --> P2["2 Fachlogik"]
  T1 --> P3["3 Pilot"]
  P2 --> P3
  P3 --> T2{"Tor 2<br/>Trefferquote reicht?"}
  T2 --> P4["4 Pipeline auf Databricks"]
  P4 --> P5["5 Server"]
  P5 --> P6["6 Erfassungs-App"]
  P4 --> P7["7 Verkauf"]
  P6 --> P7
  P6 --> P8["8 Bulk-Modus und Buch-Scan"]
  P4 --> P9["9 Bibliothek: Daten und Plugin"]
  P9 --> P10["10 Bibliotheks-App"]
  P7 --> P11["11 Abschluss der Auflösung"]
```

Phase 0 und Phase 1 beginnen gleichzeitig. Phase 0 wartet auf dich, Phase 1 und 2 nicht.

| Phase | Ergebnis | Was du dafür tust |
| --- | --- | --- |
| 0 | Liste: was die Free Edition kann | Databricks-Konto, Mistral-Schlüssel, ein Testlauf am Handy und am NAS |
| 1 | Repository mit Prüfungen und Verträgen | nichts |
| 2 | Fachlogik, vollständig getestet | nichts |
| 3 | Trefferquote je Sprache aus echten Fotos | zehn Böden fotografieren, rund 250 Ergebnisse durchsehen |
| 4 | Pipeline läuft auf Databricks | einen Testkasten hochladen und Ergebnis ansehen |
| 5 | Gegenstelle für die App | nichts außer Abnahme |
| 6 | Erfassungs-App am Handy | App installieren, einen Boden erfassen |
| 7 | Verkaufslisten und Liste besonderer Bücher | Stichprobe von 50 Büchern scannen, Entscheidungen treffen |
| 8 | ganzer Kasten in einem Zug, Buch-Automatik | einen Kasten abfahren, zehn Bücher scannen |
| 9 | Bibliothek auf dem NAS | Paket installieren, BOOKcook-Datei exportieren |
| 10 | Bibliotheks-App | App installieren, im Alltag benutzen |
| 11 | Auflösung abgeschlossen, Sammlung gelöscht | Löschung freigeben |

## Phase 0: Zugriffstest

Ziel: jede Annahme über die Free Edition einmal wirklich ausprobieren, bevor darauf gebaut wird. Jedes Paket endet mit „geht“, „geht mit Umweg“ oder „geht nicht“ und einem Beleg.

| Nr. | Paket | Abnahme | Von dir |
| --- | --- | --- | --- |
| 0.1 | Erreichbarkeit aus Databricks: ein Job ruft Mistral, DNB, Open Library, BnF, SBN, FantLab, Google Books und die Kandidaten für Russisch und Spanisch auf | Tabelle je Adresse: erreichbar ja/nein, Antwortzeit, Fehlermeldung | Databricks-Konto, Mistral-Schlüssel im Geheimnisspeicher |
| 0.2 | Mistral liest ein Bild: ein künstliches Regalbild mit bekannten Titeln geht an Mistral Large 4 | Antwort enthält Rahmen und Titel; Kosten und Dauer je Aufruf stehen dabei | nichts |
| 0.3 | Leere Databricks App mit `GET /v1/info` | Aufruf im Browser zeigt die Antwort; App erreicht Mistral | nichts |
| 0.4 | Anmeldung vom Handy: kleines Testprogramm meldet sich an der App an und lädt ein Foto in voller Größe hoch, auch im Hintergrund und nach Neustart | Foto liegt im Bildspeicher, obwohl das Testprogramm geschlossen war | Testprogramm am Pixel installieren, einmal anmelden |
| 0.5 | Betriebsdatenbank: steht der App PostgreSQL zur Verfügung? | Antwort ja/nein; bei nein Messung, wie schnell Tabellen als Ersatz antworten | nichts |
| 0.6 | Enger Zugang für das NAS: ein Zugang, der nur ein Schema lesen und nur in einen Ordner schreiben darf, über SQL- und Dateischnittstelle von außen | Lesen im erlaubten Schema geht, im fremden Schema scheitert es | nichts |
| 0.7 | Leeres Testpaket auf dem NAS | Paket lässt sich installieren, starten, stoppen und entfernen | Modell und DSM-Version nennen, Paket installieren |
| 0.8 | Mistrals Bedingungen zu Speicherung und Training lesen und zusammenfassen | kurze Notiz mit Quelle | entscheiden, ob das für Regalfotos annehmbar ist |
| 0.9 | Kataloge für Russisch und Spanisch: Kandidaten mit je 20 ISBNs abfragen | Trefferquote je Katalog | 20 ISBNs je Sprache aus dem Bestand abtippen oder scannen |

**Tor 1.** Aus den Ergebnissen folgt je Zeile ein Weg:

| Ergebnis | Weg |
| --- | --- |
| Databricks erreicht Mistral nicht | bezahlter Zugang, oder die Pipeline ruft Mistral von außerhalb auf und schreibt nur die Ergebnisse nach Databricks; eigene Entscheidung nötig |
| App nimmt keine großen Fotos an | Erfassungs-App lädt direkt in den Bildspeicher, die App meldet nur die Aufnahme |
| Anmeldung im Hintergrund geht nicht | Upload nur bei geöffneter App, oder Zugang über einen eigenen Schlüssel statt OAuth |
| Kein PostgreSQL | Betriebsdaten in Tabellen |
| Kein enger Zugang | Bibliothek in einem eigenen Databricks-Konto, damit „ein Zugang, eine Sammlung“ gilt |
| Testpaket läuft nicht | Kleinrechner als Server, NAS nur als Speicher |

Jede Abweichung vom Konzept wird als Entscheidung festgehalten.

## Phase 1: Grundgerüst und Verträge

| Nr. | Paket | Abnahme | Tests |
| --- | --- | --- | --- |
| 1.1 | Python-Projekt für `core/` mit Formatierung, statischer Prüfung und Testlauf; Prüfungen laufen auf GitHub bei jeder Änderung | ein absichtlich fehlerhafter Test-Pull-Request wird rot | – |
| 1.2 | Sperre gegen private Daten: Hook und Prüfung auf GitHub blockieren Bilder, Datenbanken, Tabellen und Zugangsdaten | Versuch, ein Foto einzuchecken, scheitert mit verständlicher Meldung | Hook mit künstlichen Dateien |
| 1.3 | Schema der KI-Antworten in `contracts/`: Rücken finden, Rücken lesen, Ausgabe wählen, Vorschlag für besondere Bücher | je Schema ein gültiges und ein ungültiges Beispiel in Alltagssprache erklärt | Beispiele gegen Schema |
| 1.4 | Ereignisse in `contracts/`: Korrektur, Standort, Status, Entscheidung, Vormerkung, Notiz, Lesestatus; jedes mit Kennung, Gerät, Sammlung | Liste der Ereignisse mit je einem Beispiel | Beispiele gegen Schema |
| 1.5 | API-Beschreibung Version 1 mit allen Aufrufen aus dem Konzept und der Liste der Fähigkeiten für `info` | lesbare Übersicht der Aufrufe | Beschreibung ist gültig; Beispiele passen |
| 1.6 | Künstlicher Beispielbestand: erfundene Bücher in sechs Sprachen, erzeugte Regalbilder mit bekanntem Inhalt | Bilder ansehen: sehen aus wie ein Regal, Titel sind erfunden | Erzeugung ist wiederholbar |
| 1.7 | `CLAUDE.md` um die echten Befehle ergänzen; Regeln je Ordner | – | – |

Die erzeugten Regalbilder aus 1.6 sind Programmausgabe und werden nicht eingecheckt, nur das Programm, das sie erzeugt.

## Phase 2: Fachlogik

Alles in `core/`, ohne Databricks, mit Tests gegen den künstlichen Bestand. Diese Phase braucht nichts von dir; die Abnahme geschieht mit Phase 3 an echten Fotos.

| Nr. | Paket | Wichtigste Tests |
| --- | --- | --- |
| 2.1 | Begriffe: Ausgabe, Exemplar, Standort, Aufnahme, Buchrücken, Status mit erlaubten Wechseln | unerlaubter Statuswechsel wird abgelehnt |
| 2.2 | ISBN: prüfen, 10 nach 13 umrechnen, Sprachgruppe ablesen | bekannte Prüfziffern, Tippfehler |
| 2.3 | Standort: QR-Inhalt lesen und prüfen, Sammlung abgleichen | fremde Sammlung führt zu Rückfrage |
| 2.4 | Umschrift Kyrillisch nach Latein und Suchschlüssel; Artikel je Sprache beim Vergleich ignorieren | „Достоевский“ und „Dostojewski“ finden einander |
| 2.5 | Anschlüsse als Schnittstellen: Bildmodell, Katalog, Bildspeicher, Tabellenspeicher; dazu je eine Attrappe für Tests | Attrappen liefern festgelegte Antworten |
| 2.6 | Antwortspeicher: Antwort je Bild, Modell und Prompt-Version nur einmal holen | zweiter Aufruf fragt das Modell nicht |
| 2.7 | Freistellen: Rahmen prüfen, ausschneiden, drehen, beide Leserichtungen | schräge und überlappende Rahmen |
| 2.8 | Lesen: Antwort gegen Schema prüfen, einmal wiederholen, sonst leer | ungültige Antwort wird nie übernommen |
| 2.9 | Bestimmen: Sprache wählt Katalog, Kandidatenliste, Auswahl nur aus der Liste, Rückfall auf Open Library und Google Books | Modell nennt Titel außerhalb der Liste: wird verworfen |
| 2.10 | Kataloganschlüsse DNB und Open Library mit Abfragelimit | aufgezeichnete Antworten, Limit wird eingehalten |
| 2.11 | Zuordnung von Exemplaren nach Entscheidung 0014: gleiche Fotos, neue Aufnahme, unsicher | Neuberechnung mit verschobenen Rahmen behält jede Kennung |
| 2.12 | Stand aus Ereignissen berechnen: Reihenfolge des Eingangs, doppelte Kennungen, Korrektur schlägt KI | doppelt und vertauscht gesendet ergibt denselben Stand |
| 2.13 | Verkaufsweg aus Regeln in `config/`; Sperre nach Entscheidung 0013 | ungeprüftes, unbestimmtes oder vorgemerktes Buch kommt in keine Liste |
| 2.14 | Kostenbremse: Tageslimit, Warteschlange hält an | Limit erreicht: nichts geht verloren, nichts wird gefragt |

## Phase 3: Pilot

Ziel: Trefferquote je Sprache an echten Fotos, ohne App und ohne die ganze Pipeline. Die Fachlogik aus Phase 2 läuft dafür als einfacher Stapellauf über einen Ordner mit Fotos, in Databricks oder lokal.

| Nr. | Paket | Abnahme | Von dir |
| --- | --- | --- | --- |
| 3.1 | QR-Etiketten zum Ausdrucken, je Kasten und Boden | Etiketten drucken, mit dem Handy lesbar | Etiketten drucken und anbringen |
| 3.2 | Stapellauf: Fotos aus einem Ordner, QR im Bild lesen, freistellen, lesen, bestimmen; Ergebnisse als Bronze und Silber | Zusammenfassung je Boden: gefunden, sicher, unsicher, unlesbar, Kosten | zehn Böden fotografieren und hochladen; mindestens 50 Bücher je Sprache, die eigens bewertet werden soll |
| 3.3 | Prüfseite: zeigt je Buch den Rückenausschnitt neben gelesenem Titel, Autor und gewählter Ausgabe; ein Tipp für richtig, falsch, erfunden, übersehen | Seite öffnen, einen Boden durchklicken | alle Bücher des Pilots einmal bewerten |
| 3.4 | Auswertung in `evals/`: je Sprache richtige Titel, erfundene Titel, übersehene Bücher, Kosten; Sicherheit des Modells gegen echte Trefferquote | Bericht auf einer Seite | lesen |
| 3.5 | Prompts in `prompts/` verbessern, jeweils mit Auswertung gegen die vorige Version | Vergleichstabelle alt gegen neu | – |
| 3.6 | Bulk-Probe: ein Kasten mit vielen überlappenden Einzelfotos, Ausrichtung und Zusammenführen nach Position | Buchzahl je Boden gegen deine Zählung | einen Kasten in Überlappung fotografieren, Bücher je Boden zählen |
| 3.7 | Stichprobe Verkauf: 50 Bücher mit Barcode bei Sell4More prüfen, mit und ohne Vorsortierung | Tabelle: Ankaufsquote, Preise, Zeit je Buch | 50 Bücher scannen, Zeit stoppen |

Fotos und Bewertungen liegen im Bildspeicher der Entwicklungsumgebung, nie im Repository. Ein Fünftel der bewerteten Bücher wird zurückgelegt und für die Verbesserung der Prompts nicht angesehen.

**Tor 2.** Du entscheidest anhand des Berichts:

| Ergebnis | Weg |
| --- | --- |
| mindestens 90 % richtig, höchstens 2 % erfunden | weiter mit Phase 4 |
| eine Sprache fällt durch | diese Sprache über Buch-Scan statt Regalfoto; zweites Modell vergleichen |
| Freistellen ist das Problem, Lesen nicht | Rahmen mit einem eigenen Erkennungsmodell statt Mistral finden |
| Bulk-Probe zählt falsch | Phase 8 ohne Bulk-Modus, Regalfoto je Boden bleibt |
| Vorsortierung spart keine Zeit | Verkaufsweg vereinfachen: alles mit Barcode scannen, Pipeline liefert nur Überblick und besondere Bücher |

Die Schwellenwerte aus Pilot und Stichprobe kommen nach `config/`.

## Phase 4: Pipeline auf Databricks

| Nr. | Paket | Abnahme | Tests |
| --- | --- | --- | --- |
| 4.1 | Bundle mit zwei Umgebungen; Anlegen einer Sammlung erzeugt Schema, Bildspeicher und Zugänge | zwei Sammlungen anlegen; Daten der einen sind in der anderen nicht sichtbar | Abfrage über Sammlungen scheitert |
| 4.2 | Bronze: Aufnahmen, Fotos, Buchrücken, Buchseiten; Prüfsumme gegen Dubletten; Abschlussdatei startet den Lauf | dasselbe Foto zweimal hochladen ergibt einen Eintrag | doppelter Lauf ändert nichts |
| 4.3 | Silber: Ausgaben, Exemplare, Standorte, Korrekturen, Entscheidungen, Statusverlauf | Testkasten erscheint mit richtigen Standorten | Neuberechnung behält Kennungen und Korrekturen |
| 4.4 | Aufträge: Stand je Foto, Wiederholung bei Fehlern, Meldung nach mehreren Versuchen | absichtlich kaputtes Bild erscheint als Fehler, der Rest läuft durch | Fehler hält andere Fotos nicht auf |
| 4.5 | Datenprüfung bei jedem Lauf | Bericht nach dem Lauf | Pflichtfelder, ISBN, Standort, Entscheidung ohne Exemplar |
| 4.6 | Weitere Kataloge nach Ergebnis von 0.9: BnF, SBN, Russisch, Spanisch; je Katalog über den Skill `katalog-anbinden` | je Sprache fünf bekannte Bücher werden gefunden | aufgezeichnete Antworten |
| 4.7 | Agent für schwierige Fälle: höchstens zehn Suchschritte, Kostenlimit je Buch, Vorschlag mit Fundstellen | fünf schwierige Bücher aus dem Pilot: Vorschläge mit Quelle | Limit wird eingehalten; Ergebnis wird gespeichert und nicht neu gesucht |
| 4.8 | Kostenbremse und Seite „Pipeline“ im Dashboard: Trefferquote, offene Prüfungen, Kosten | Dashboard öffnen | Zahlen stimmen mit Testdaten überein |
| 4.9 | Gesamtlauf mit künstlichem Testkasten vom Foto bis zum Dashboard | läuft ohne Eingriff durch | Teil der Prüfung vor jeder Version |

## Phase 5: Server

Die Databricks App als Gegenstelle der Erfassungs-App.

| Nr. | Paket | Abnahme | Tests |
| --- | --- | --- | --- |
| 5.1 | Vertragstests: eine Testreihe, die jedes Backend gegen die API-Beschreibung prüft | – | laufen gegen den Server und später gegen das Plugin |
| 5.2 | `info`, Anmeldung, ein Zugang je Sammlung | falsche Sammlung wird abgelehnt | Vertragstests |
| 5.3 | `captures`: Aufnahmen annehmen, feste Kennung, Wiederaufnahme nach Abbruch | abgebrochener Upload setzt fort, kein doppeltes Foto | doppelter Upload |
| 5.4 | Schneller Weg: Regalfoto und Buch sofort lesen, Ergebnis nach Bronze, derselbe Code und Prompt wie die Pipeline | Foto hochladen, Rückmeldung in ein bis zwei Minuten | Pipeline fragt danach nicht erneut |
| 5.5 | `results` und `events`: Posteingang und Rückweg der Korrekturen | Korrektur senden, Ergebnis ändert sich; spätere KI-Antwort überschreibt sie nicht | doppelte und vertauschte Ereignisse |
| 5.6 | `changes` und `images`: Änderungsnummern je Sammlung, Thumbnails | – | Vertragstests |
| 5.7 | Betriebsdaten lassen sich aus den Tabellen neu aufbauen | Betriebsdatenbank leeren, App zeigt danach denselben Stand | Neuaufbau |

## Phase 6: Erfassungs-App, erste Version

| Nr. | Paket | Abnahme am Handy | Tests |
| --- | --- | --- | --- |
| 6.1 | Projekt mit gemeinsamen Modulen: API-Zugriff, lokale Datenbank, Gestaltung; Installationsdatei entsteht bei jeder Version | App installieren und öffnen | Aufbau der Module |
| 6.2 | Anmeldung und aktive Sammlung, immer groß sichtbar; Zustand der Databricks App | gestoppte App wird angezeigt, nicht als Fehler | – |
| 6.3 | Standort per QR setzen; Rückfrage bei fremder Sammlung | Etikett einer anderen Sammlung scannen: App fragt nach | QR-Fälle |
| 6.4 | Kamera: Foto sofort speichern, Hinweis bei Unschärfe und Dunkelheit ohne Sperre | zehn Fotos hintereinander ohne Wartezeit | Schärfeprüfung mit Beispielbildern |
| 6.5 | Warteschlange: Upload im Hintergrund, Fortsetzen nach Netzausfall und Neustart, Ortsdaten entfernen | Flugmodus an, fotografieren, Handy neu starten, Flugmodus aus: alles kommt an | Netzausfall, Neustart, Dubletten |
| 6.6 | Posteingang je Boden: Zähler, Nachfoto zuerst, Boden mit einem Tipp freigeben | Boden erfassen, Rückmeldung erscheint, freigeben | Reihenfolge, offene Fragen bleiben |
| 6.7 | Korrigieren und bestätigen einzelner Ausgaben, Barcode nachscannen | falschen Titel korrigieren; bleibt nach neuem Lauf | Ereignisse |
| 6.8 | Vormerken mit einem Tipp | vorgemerktes Buch erscheint in der Liste besonderer Bücher | Ereignis |

## Phase 7: Verkauf

| Nr. | Paket | Abnahme | Tests |
| --- | --- | --- | --- |
| 7.1 | Gold Verkauf: Verkaufsweg mit Begründung je Buch aus Regeln in `config/` | Liste eines Kastens mit Weg und Grund | jede Regel mit Beispiel |
| 7.2 | Besondere Bücher: Regeln und Mistral schlagen vor, mit Art, Grund und Beleg; kein Geldwert | Liste des Pilotbestands ansehen: Gründe sind nachvollziehbar | Vorschlag ohne Beleg wird verworfen |
| 7.3 | Sperre: nur geprüfte, bestimmte, nicht vorgemerkte Bücher kommen in Listen | vorgemerktes Buch fehlt in jeder Liste, bis entschieden | alle Wege in eine Liste |
| 7.4 | ISBN-Listen in Blöcken zu 100, Pakete, Status „angenommen“ | Liste herunterladen und bei Sell4More einfügen | Blockgröße, keine ISBN doppelt |
| 7.5 | Verkauf in der App: Liste nach Kasten und Boden, Barcode scannen, Entscheidung für besondere Bücher, Status setzen | ein Paket von der Liste bis „abgegeben“ durchspielen | Statuswechsel |
| 7.6 | Seite „Verkauf“ im Dashboard; Vorschlag, eine Gruppe nicht mehr zu scannen | Dashboard öffnen | Zahlen gegen Testdaten |
| 7.7 | Kontrollstichprobe: 50 zufällige, nicht vorgemerkte Bücher zur Durchsicht | Liste durchsehen | Auswahl ist zufällig und wiederholbar |

## Phase 8: Bulk-Modus und Buch-Scan

Nur die Teile, die Tor 2 freigegeben hat.

| Nr. | Paket | Abnahme am Handy | Tests |
| --- | --- | --- | --- |
| 8.1 | Abfahren: selbst auslösen bei genug Verschiebung, Bewegungsdaten mitschreiben, Warnung bei Tempo und Lücken | einen Kasten abfahren, Führung ist verständlich | aufgezeichnete Bildfolgen |
| 8.2 | Pipeline für Kästen: Böden erkennen, Einzelbilder ausrichten, Funde nach Position zusammenführen | Buchzahl je Boden stimmt mit deiner Zählung | Doppelexemplare und mehrbändige Werke bleiben getrennt |
| 8.3 | Rückmeldung je Kasten mit Lücken; Lücke als Regalfoto nachholen | Lücke wird gemeldet und lässt sich schließen | Zuordnung des Nachfotos |
| 8.4 | Erkennungsmodell am Handy: Buch und Seite, Schärfe, Spiegelung; hinter einer Schnittstelle | zehn Bücher scannen, ohne auf das Display zu sehen | aufgezeichnete Bildfolgen |
| 8.5 | Buch-Automatik: Seiten in beliebiger Reihenfolge, Barcode nebenbei, Ansagen, Ton, Überspringen | wie 8.4 | Ablauf als Zustandsfolge |
| 8.6 | Vorschau über Gemini Nano, nur wo vorhanden | Titel erscheint sofort; auf anderem Handy fehlt nur die Vorschau | Rückfall ohne Gemini Nano |
| 8.7 | Zuordnung eines Scans zu einem bereits erfassten Buch | Buch aus dem Regal scannen: kein zweites Exemplar | Zuordnungsfälle |

Für 8.4 braucht es Trainingsbilder. Sie entstehen aus aufgezeichneten Scans echter Bücher und bleiben privat. Vor dem Bau wird geprüft, ob ein fertiges Modell für Objekterkennung genügt.

## Phase 9: Bibliothek, Daten und Plugin

| Nr. | Paket | Abnahme | Von dir |
| --- | --- | --- | --- |
| 9.1 | Gold Bibliothek: Cover, Klappentext, Themen je Angabe mit Quelle; eigenes Foto schlägt Netz; leer statt erfunden | zwanzig Bücher ansehen: Angaben stimmen, Quellen stehen dabei | – |
| 9.2 | Buchrücken für die Regalansicht: schärfste Aufnahme, entzerren, Helligkeit angleichen, Größenverhältnis halten | ein Boden als Bild: sieht aus wie das Regal | – |
| 9.3 | Thumbnails in zwei Größen, Name aus dem Inhalt; Änderungsnummern und Änderungsdatei | – | – |
| 9.4 | Plugin, Grundlage: Paket für die Prozessorfamilie des NAS, Datenbank, Start und Stopp | Paket installieren, Statusseite öffnen | Paket installieren |
| 9.5 | Abgleich: stündlich Änderungsdatei lesen, nur Änderungen holen, „Jetzt abgleichen“, wöchentlicher Vollvergleich | Korrektur in Databricks erscheint nach dem Abgleich auf dem NAS | – |
| 9.6 | API des Plugins; besteht die Vertragstests aus 5.1 | – | – |
| 9.7 | Geräteschlüssel je Person, einzeln sperrbar | zweites Handy anmelden, wieder sperren | – |
| 9.8 | Rückweg: Korrekturen, Standort, Status und Scans als Dateien in den Eingangsordner | Korrektur am NAS überlebt den nächsten Abgleich | – |
| 9.9 | Nutzung: Lesestatus, Bewertung, Notizen, Schlagwörter je Person; tägliche Kopie in einen freigegebenen Ordner | Notiz anlegen, Kopie liegt am nächsten Tag im Ordner | Ordner in die Sicherung des NAS aufnehmen |
| 9.10 | Sicherung von Originalfotos und Tabellen auf das NAS; Wiederherstellung | eine Sammlung in der Entwicklungsumgebung aus der Sicherung wiederherstellen | – |
| 9.11 | BOOKcook-Import: Profil, Vorschau, neu, gleich, widersprüchlich; unbekannte Spalten aufheben | deine Exportdatei einlesen, Vorschau stimmt | Exportdatei aus BOOKcook erzeugen, Feldnamen nennen |
| 9.12 | BOOKcook-Export und weitere Formate: CSV, BibTeX, MARC; Test hin und zurück | Datei in BOOKcook einlesen | Import in BOOKcook ausprobieren, auch mit kyrillischen Titeln |

## Phase 10: Bibliotheks-App

| Nr. | Paket | Abnahme am Handy |
| --- | --- | --- |
| 10.1 | Grundlage aus den gemeinsamen Modulen; Katalog als Kopie am Handy; Stand des Abgleichs sichtbar | App im Flugmodus öffnen: Katalog ist da |
| 10.2 | Suche in Originalschrift und Umschrift, Filter und Sortierung bleiben beim Wechsel erhalten; Filter „ohne Standort“, „ohne Rücken“, „ohne Cover“ | „Dostojewski“ findet kyrillische Titel |
| 10.3 | Buchseite: Cover, Klappentext, Ausgabe, Standort mit Regalfoto, Notizen | zehn Bücher ansehen |
| 10.4 | Einfacher Buch-Scan und „Habe ich das schon?“ | neues Buch scannen: steht sofort im Katalog, Angaben folgen mit dem Abgleich |
| 10.5 | Bearbeiten: korrigieren, von Hand anlegen, Status, an anderen Standort stellen | Buch umstellen: alter Standort bleibt im Verlauf |
| 10.6 | Leseliste, gelesen, Bewertung, Wunschliste, Schlagwörter | je Person getrennt |
| 10.7 | Regalansicht: drei Zoomstufen, Rücken antippen dreht zum Cover, Lücke mit Hinweis; virtuelle Regale | ein Regal durchblättern: nur echte Rücken |
| 10.8 | Umstellen auf Databricks in den Einstellungen; Notizen warten am Handy | außer Haus umstellen, suchen, korrigieren; zu Hause kommt alles an |
| 10.9 | Inventur: Kasten erneut abfahren, fehlende, neue und falsch eingestellte Bücher | ein Buch umstellen und eines entfernen: beide werden gemeldet |
| 10.10 | Seite „Bibliothek“ im Dashboard | Dashboard öffnen |

## Phase 11: Abschluss der Auflösung

| Nr. | Paket | Abnahme |
| --- | --- | --- |
| 11.1 | Abschlussbericht: Bücher je Status, offene Entscheidungen | keine offenen Entscheidungen mehr |
| 11.2 | Löschen der Sammlung: Schema, Bildspeicher, Zugänge, Betriebsdaten; vorher Anzeige, was gelöscht wird | nach deiner ausdrücklichen Freigabe ist nichts mehr auffindbar |

## Durchgehend

- **Vor jeder Version:** Gesamtlauf mit künstlichem Testkasten, Vertragstests für beide Backends, Auswertung der KI gegen den Vergleichsbestand.
- **Bei jeder Änderung an Prompt, Modell oder Zuschnitt:** Skill `prompt-aendern`, Vergleich alt gegen neu.
- **Bei jeder Änderung an API oder Ereignissen:** Skill `api-aendern`, zuerst der Vertrag.
- **Vor jedem Pull Request:** Architekturprüfer, Testprüfer und Sicherheitsprüfer.
- **Korrekturen aus der App** ergänzen den Vergleichsbestand laufend; der zurückgelegte Teil bleibt unberührt.

## Was noch nicht planbar ist

| Punkt | Hängt ab von |
| --- | --- |
| Welche Umwege in Phase 4 bis 6 nötig sind | Tor 1 |
| Ob Bulk-Modus und Vorsortierung gebaut werden | Tor 2 |
| Kataloge für Russisch und Spanisch | Paket 0.9 |
| Felder und Zeichensatz für BOOKcook | deiner Exportdatei |
| Ob das Plugin auf dem NAS oder auf einem Kleinrechner läuft | Paket 0.7 |
