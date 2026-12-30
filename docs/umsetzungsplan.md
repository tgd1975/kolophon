# Umsetzungsplan

Dieser Plan zerlegt das [Konzept](konzept.md) in Arbeitspakete. Wie gebaut und geprüft wird, steht in der [Architektur](architektur.md).

## So ist der Plan zu lesen

- **Ein Paket wird ein Issue.** Claude legt die Issues an und arbeitet sie ab, ohne je Paket auf eine Freigabe zu warten.
- **„Nachweis“** nennt, woran sich zeigt, dass ein Paket funktioniert. Claude führt ihn selbst aus und legt den Beleg in den Pull Request: Ausgabe, Bildschirmfoto oder Aufzeichnung aus dem Emulator.
- **Den Code prüft Claude.** Jedes Abnahmekriterium bekommt mindestens einen automatischen Test.
- **Ein Pull Request je Strang und Meilenstein.** Er fasst in Alltagssprache zusammen, was jetzt geht, und zeigt die Belege. Du probierst aus, was du willst, und führst zusammen.
- **Erst bauen, dann anpassen.** Kein Paket wartet auf einen Test oder eine Entscheidung. Die Tabellen „Anpassung“ in Phase 0 und 3 legen fest, welches Ergebnis zu welchem Umbau führt. Claude folgt ihnen und berichtet.
- **Befehle** stehen hier keine. Sie kommen in die `CLAUDE.md`, sobald es sie gibt.

## Deine Beteiligung

Alles, was ein Mensch tun muss, ist zu wenigen Terminen gebündelt. Was hier nicht steht, erledigt Claude.

| Termin | Wann | Was du tust |
| --- | --- | --- |
| A Einrichtung | wann du willst, einmal | Databricks-Konto und Mistral-Schlüssel anlegen und über das sichere Formular hinterlegen; bei Mistral das Training abschalten und Zero Data Retention beantragen; Modell und DSM-Version des NAS nennen; ein Testprogramm am Handy und ein leeres Testpaket am NAS installieren |
| B Fotos | wann du willst, einmal | zehn Böden fotografieren, davon einen Kasten zusätzlich mit überlappenden Fotos; in einen Ordner hochladen. Keine Etiketten, keine Zählung |
| C Streitfälle | nach B, einmal | höchstens 30 Fälle auf der Prüfseite antippen, bei denen sich die automatische Bewertung nicht sicher ist |
| D Erfassungs-App | Phase 6, einmal | App installieren und einen Boden erfassen. Spätere Versionen meldet die App selbst, ein Tipp genügt |
| E Etiketten | Phase 6, einmal | ein Etikett je Kasten drucken und anbringen |
| F Erfassen und verkaufen | Phase 7 und 8 | die eigentliche Arbeit: Kästen aufnehmen, Barcodes scannen, Pakete abgeben |
| G NAS | Phase 9, einmal | Paket installieren, Ordner für die Sicherung nennen, eine Exportdatei aus BOOKcook erzeugen und eine Testdatei dort einlesen |
| H Bibliotheks-App | Phase 10, einmal | App installieren |
| I Freigaben | laufend | ein Pull Request je Strang und Meilenstein; Auslieferung in den Echtbetrieb; am Ende die Löschung |

Dafür entfällt gegenüber dem ersten Entwurf:

| Entfällt | Ersatz | Preis |
| --- | --- | --- |
| 250 Bücher von Hand bewerten | automatische Bewertung: Ein gelesener Titel gilt als richtig, wenn ein Katalog ihn mit passendem Autor kennt und eine zweite, unabhängige Lesung übereinstimmt. Du siehst nur Streitfälle | die Trefferquote ist eine Schätzung; Fehler, bei denen sich beide Lesungen gleich irren, fallen nicht auf |
| Bücher je Boden zählen | Vergleich des Bulk-Laufs mit den Einzelfotos desselben Kastens | ein Buch, das beide übersehen, fällt nicht auf |
| ISBNs für Russisch und Spanisch abtippen | öffentlich bekannte ISBNs aus beiden Sprachen | sagt weniger über deinen Bestand |
| Stichprobe Verkauf mit Zeitmessung | Grenzwerte beginnen mit Annahmen und passen sich aus den ersten echten Paketen an | die ersten Pakete sind schlechter vorsortiert |
| Etikett je Boden | ein Etikett je Kasten; die App zählt die Böden von oben nach unten mit | ein übersprungener Boden verschiebt die Zählung, die App fragt bei Zweifel nach |
| Tore, an denen der Bau wartet | erst bauen, dann nach Tabelle anpassen | manches wird zweimal gebaut |
| Abnahme je Paket | Belege von Claude, ein Pull Request je Strang und Meilenstein | du siehst Zwischenstände nur, wenn du willst |
| Geräteprüfung je Paket | Emulator mit aufgezeichneten Bildfolgen; am echten Gerät nur Termin D und H | Fehler, die nur am echten Gerät auftreten, zeigen sich erst bei der Nutzung |

## Erster Meilenstein: MVP

Das MVP löst die ursprüngliche Aufgabe: tausend und mehr Bücher inventarisieren und entscheiden, welche wohin verkauft werden. Es ist die Pipeline ohne alles drumherum: Fotos rein, Listen raus. Es wird zuerst und als ein Strang gebaut; die parallelen Stränge unten beginnen danach und setzen darauf auf.

**Ablauf für dich**

1. Mit der normalen Handykamera fotografieren, ein Foto je Regalboden, Kasten für Kasten, Böden von oben nach unten.
2. Fotos in einen Ordner in Databricks hochladen.
3. Listen abholen, Preise über die ISBN-Listen abfragen, lohnende Bücher aus dem Regal nehmen und mit der App des Ankäufers scannen.

| Nr. | Paket | Nachweis | Bezug |
| --- | --- | --- | --- |
| M.1 | Projekt für `core/` mit Prüfungen auf GitHub; Sperre gegen private Daten | fehlerhafte Änderung wird rot; Foto lässt sich nicht einchecken | 1.1, 1.2 |
| M.2 | Schema der KI-Antworten: Rücken finden, Rücken lesen, Ausgabe wählen | Beispiele gegen Schema | 1.3 |
| M.3 | Künstlicher Beispielbestand mit erzeugten Regalbildern | Bilder ansehen | 1.6 |
| M.4 | Fachlogik: Begriffe, ISBN, Standort aus der Reihenfolge der Fotos, Anschlüsse mit Attrappen, Antwortspeicher, Freistellen, Lesen, Bestimmen, Kostenbremse | Tests | 2.1, 2.2, 2.5 bis 2.9, 2.14, 3.1 |
| M.5 | Erkennungsmodell für Buchrücken, nur die Fassung für die Pipeline | Trefferquote auf zurückgelegten künstlichen Bildern | 2.15 |
| M.6 | Kataloge DNB und Open Library | bekannte Bücher werden gefunden | 2.10 |
| M.7 | Verkaufsweg aus Regeln in `config/` | jede Regel mit Beispiel | 2.13 |
| M.8 | Pipeline für eine Sammlung: Bronze, Silber, Gold Verkauf; doppelter Lauf ändert nichts; Fehler eines Fotos hält die anderen nicht auf | künstlicher Testkasten läuft vom Foto bis zur Liste durch | 4.1 bis 4.4, 7.1 |
| M.9 | Inventarliste als Tabelle zum Herunterladen: Titel, Autor, Jahr, Sprache, ISBN, Standort, Verkaufsweg mit Grund | Liste des Testkastens stimmt mit dem bekannten Inhalt überein | neu |
| M.10 | ISBN-Listen in Blöcken zu 100 | keine ISBN doppelt, Blockgröße stimmt | 7.4 |
| M.11 | Liste „nicht erkannt“: Bildausschnitt, Standort und was gelesen wurde, als eine Seite zum Durchsehen | unlesbar gemachte Rücken des Testkastens erscheinen dort | neu |
| M.12 | Optional: Export der Inventarliste für BOOKcook, CSV mit Semikolon und Feldnamen in der ersten Zeile, Spalten aus einem Profil | Datei entspricht dem Profil; mit deiner echten Exportdatei als Vorlage wird das Profil angepasst | 9.12, nur Export |
| M.13 | Zugriffstest, soweit das MVP ihn braucht: Databricks erreicht Mistral, DNB und Open Library; Mistral liest ein Bild; Training bei Mistral ist abgeschaltet | Tabelle je Adresse | 0.1, 0.2, 0.8 |
| M.14 | Auswertung an deinen Fotos: zweite Lesung und Katalog, Bericht mit geschätzter Trefferquote; Nachtrainieren des Erkennungsmodells | Bericht auf einer Seite | 3.3 bis 3.5, 2.16 |

**Nicht im MVP:** beide Apps, Server und gemeinsame API, Synology-Plugin, Bibliothek, Import aus BOOKcook, Bulk-Modus, Buch-Automatik, Erkennungsmodell am Handy, Ereignisse und Abgleich, Agent für schwierige Fälle, weitere Kataloge. Korrekturen von Hand gibt es im MVP nicht; was falsch gelesen ist, steht falsch in der Liste oder unter „nicht erkannt“.

**Von dir:** Databricks-Konto und Mistral-Schlüssel hinterlegen, bei Mistral das Training abschalten und Zero Data Retention beantragen, fotografieren und hochladen, am Ende die Liste „nicht erkannt“ durchsehen. Für M.12 eine Exportdatei aus BOOKcook als Vorlage, falls du den Export willst.

**Grenze:** Die ISBN aus dem Katalog gehört nicht immer zu genau deiner Ausgabe. Zum Vorsortieren reicht das; verbindlich wird der Preis erst beim Scannen des Barcodes.

Alles aus dem MVP bleibt im vollen System erhalten. In den Tabellen der Phasen unten sind die Pakete aus der Spalte „Bezug“ damit erledigt oder zur Hälfte erledigt.

## Überblick: erst bauen, dann anpassen

Nach dem MVP wird alles Weitere ohne Pause gebaut, gegen den künstlichen Beispielbestand und gegen Attrappen für Mistral, Kataloge, Databricks und NAS. Zugriffstest und Pilot halten nichts auf. Sie laufen, sobald Zugänge und Fotos da sind, und ihre Ergebnisse führen zu Anpassungen am fertigen Bau.

```mermaid
flowchart TB
  P1["1 Verträge, Attrappen, künstlicher Bestand<br/>einziger Schritt, auf den alle warten"]
  P1 --> SA["Strang A<br/>Fachlogik und Pipeline<br/>Phasen 2, 4, 7, 9"]
  P1 --> SB["Strang B<br/>Server<br/>Phase 5"]
  P1 --> SC["Strang C<br/>gemeinsame App-Module, Erfassungs-App<br/>Phasen 6, 7, 8"]
  P1 --> SD["Strang D<br/>Synology-Plugin, BOOKcook<br/>Phase 9"]
  P1 --> SE["Strang E<br/>Bibliotheks-App<br/>Phase 10"]
  P1 --> SF["Strang F<br/>Auswertung, Pilot-Werkzeug, Zugriffstest<br/>Phasen 0, 3"]
  SA --> Z["Zusammenführen<br/>Vertragstests, Gesamtlauf"]
  SB --> Z
  SC --> Z
  SD --> Z
  SE --> Z
  SF -. Anpassungen .-> Z
  Z --> P11["11 Abschluss der Auflösung"]
```

Der Preis: Hält eine Annahme über die Free Edition nicht, wird ein Teil umgebaut. Die Anschlüsse aus Phase 2 halten diesen Teil klein, weil Fachlogik und Apps davon nichts merken.

## Parallele Stränge

Nach dem MVP und dem Rest von Phase 1 arbeiten sechs Stränge gleichzeitig. Die Phasen unten ordnen die Pakete nach Thema; gebaut wird nach Strängen.

| Strang | Ordner | Pakete | Baut gegen |
| --- | --- | --- | --- |
| A Fachlogik und Pipeline | `core/`, `pipeline/`, `config/`, `prompts/`, `modelle/` | 2.x, 4.x, 7.1, 7.4, 7.6, 7.7, 8.2, 8.3, 9.1 bis 9.3 | Attrappen für Bildmodell, Katalog und Speicher; künstlicher Bestand |
| B Server | `server/` | 5.x | Vertrag; Attrappe der Fachlogik, bis Strang A liefert |
| C Erfassungs-App | `apps/gemeinsam/`, `apps/erfassung/` | 6.x, 7.5, 8.1, 8.4 bis 8.7 | Attrappen-Backend aus dem Vertrag; aufgezeichnete Bildfolgen |
| D Synology-Plugin | `synology/` | 9.4 bis 9.12 | Vertrag; Beispieldateien des Abgleichs; künstliche BOOKcook-Datei |
| E Bibliotheks-App | `apps/bibliothek/` | 10.x | Attrappen-Backend; gemeinsame Module aus Strang C |
| F Auswertung und Tests am Echten | `evals/` | 0.x, 3.x | künstliche Regalbilder, später echte Fotos |

Damit das ohne Reibung geht:

- **Der Vertrag ist die einzige Naht.** Kein Strang liest den Code eines anderen. Was ein Strang von einem anderen braucht, steht in `contracts/`.
- **Ein Strang, ein Ordner.** Zwei Stränge ändern nie dieselbe Datei. Jeder Strang arbeitet in einer eigenen Arbeitskopie auf einem eigenen Branch.
- **Vertragsänderungen einzeln.** Braucht ein Strang eine Änderung am Vertrag, geht sie als eigener, kleiner Schritt über den Skill `api-aendern` zuerst in den Hauptstand. Die anderen Stränge holen sie nach.
- **Attrappen statt Warten.** Phase 1 liefert ein Attrappen-Backend, das die API mit dem künstlichen Bestand beantwortet, und Beispieldateien für den Abgleich. Dieselben Vertragstests laufen gegen Attrappe, Server und Plugin; so verhalten sich alle drei gleich.
- **Gemeinsame App-Module zuerst.** Strang C beginnt mit API-Zugriff, lokaler Datenbank und Gestaltung in `apps/gemeinsam/`. Strang E startet, sobald deren Schnittstellen stehen, nicht erst, wenn sie fertig sind.
- **Früh und oft zusammenführen.** Sobald zwei Stränge ein Gegenstück fertig haben, ersetzt das echte Teil die Attrappe, und Vertragstests und Gesamtlauf laufen. Das geschieht laufend, nicht erst am Ende.
- **Innerhalb eines Strangs** laufen unabhängige Pakete ebenfalls nebeneinander, etwa jeder Katalog, jedes Exportformat und jeder Bildschirm der Apps.

Grenzen: Phase 1 bleibt der eine Schritt vor allem anderen. Vertragsänderungen und das Zusammenführen sind einzeln. Ein Pull Request je Strang und Meilenstein hält die Zahl deiner Freigaben klein.

## Phase 0: Zugriffstest

Ziel: jede Annahme über die Free Edition einmal wirklich ausprobieren. Der Bau wartet nicht darauf. Jedes Paket endet mit „geht“, „geht mit Umweg“ oder „geht nicht“ und einem Beleg.

| Nr. | Paket | Nachweis | Von dir |
| --- | --- | --- | --- |
| 0.1 | Erreichbarkeit aus Databricks: ein Job ruft Mistral, DNB, Open Library, BnF, SBN, FantLab, Google Books und die Kandidaten für Russisch und Spanisch auf | Tabelle je Adresse: erreichbar ja/nein, Antwortzeit, Fehlermeldung | Termin A |
| 0.2 | Mistral liest ein Bild: ein künstliches Regalbild mit bekannten Titeln geht an Mistral Large 4 | Antwort enthält Rahmen und Titel; Kosten und Dauer je Aufruf stehen dabei | nichts |
| 0.3 | Leere Databricks App mit `GET /v1/info` | Aufruf im Browser zeigt die Antwort; App erreicht Mistral | nichts |
| 0.4 | Anmeldung vom Handy: kleines Testprogramm meldet sich an der App an und lädt ein Foto in voller Größe hoch, auch im Hintergrund und nach Neustart. Es prüft sich selbst und meldet das Ergebnis | Foto liegt im Bildspeicher, obwohl das Testprogramm geschlossen war | Termin A |
| 0.5 | Betriebsdatenbank: steht der App PostgreSQL zur Verfügung? | Antwort ja/nein; bei nein Messung, wie schnell Tabellen als Ersatz antworten | nichts |
| 0.6 | Enger Zugang für das NAS: ein Zugang, der nur ein Schema lesen und nur in einen Ordner schreiben darf, über SQL- und Dateischnittstelle von außen | Lesen im erlaubten Schema geht, im fremden Schema scheitert es | nichts |
| 0.7 | Leeres Testpaket auf dem NAS | Paket meldet nach dem Start selbst, dass es läuft | Termin A |
| 0.8 | Mistral datensparsam einrichten: Training abschalten, Zero Data Retention beantragen; prüfen, ob sie für das verwendete Modell gilt | Bildschirmfoto der Einstellung; Antwort von Mistral zum Antrag | Termin A: Schalter umlegen, Antrag absenden |
| 0.9 | Kataloge für Russisch und Spanisch: Kandidaten mit je 20 ISBNs abfragen | Trefferquote je Katalog, mit öffentlich bekannten ISBNs | nichts |
| 0.10 | Rechenwege am Handy: Das Testprogramm aus 0.4 lässt das Erkennungsmodell auf CPU und GPU laufen und zeigt, wie lange ein Bild dauert. Die TPU entfällt: Das Tensor SDK nennt nur Tensor G5 und G6, das Pixel 9 hat den G4 | Tabelle mit zwei Zeilen am Bildschirm | Termin A |

**Anpassung.** Aus den Ergebnissen folgt je Zeile ein Umbau. Claude folgt der Tabelle und berichtet:

| Ergebnis | Weg |
| --- | --- |
| Databricks erreicht Mistral nicht | die Pipeline ruft Mistral von außerhalb auf und schreibt die Ergebnisse nach Databricks. Ein bezahlter Zugang kostet Geld und kommt nur auf deinen Wunsch |
| App nimmt keine großen Fotos an | Erfassungs-App lädt direkt in den Bildspeicher, die App meldet nur die Aufnahme |
| Anmeldung im Hintergrund geht nicht | Upload nur bei geöffneter App, oder Zugang über einen eigenen Schlüssel statt OAuth |
| Kein PostgreSQL | Betriebsdaten in Tabellen |
| Kein enger Zugang | Bibliothek in einem eigenen Databricks-Konto, damit „ein Zugang, eine Sammlung“ gilt |
| Testpaket läuft nicht | Kleinrechner als Server, NAS nur als Speicher |

Jede Abweichung vom Konzept wird als Entscheidung festgehalten.

## Phase 1: Grundgerüst und Verträge

| Nr. | Paket | Nachweis | Tests |
| --- | --- | --- | --- |
| 1.1 | Python-Projekt für `core/` mit Formatierung, statischer Prüfung und Testlauf; Prüfungen laufen auf GitHub bei jeder Änderung | ein absichtlich fehlerhafter Test-Pull-Request wird rot | – |
| 1.2 | Sperre gegen private Daten: Hook und Prüfung auf GitHub blockieren Bilder, Datenbanken, Tabellen und Zugangsdaten | Versuch, ein Foto einzuchecken, scheitert mit verständlicher Meldung | Hook mit künstlichen Dateien |
| 1.3 | Schema der KI-Antworten in `contracts/`: Rücken finden, Rücken lesen, Ausgabe wählen | je Schema ein gültiges und ein ungültiges Beispiel in Alltagssprache erklärt | Beispiele gegen Schema |
| 1.4 | Ereignisse in `contracts/`: Korrektur, Standort, Status, Entscheidung, Notiz, Lesestatus; jedes mit Kennung, Gerät, Sammlung | Liste der Ereignisse mit je einem Beispiel | Beispiele gegen Schema |
| 1.5 | API-Beschreibung Version 1 mit allen Aufrufen aus dem Konzept und der Liste der Fähigkeiten für `info` | lesbare Übersicht der Aufrufe | Beschreibung ist gültig; Beispiele passen |
| 1.6 | Künstlicher Beispielbestand: erfundene Bücher in sechs Sprachen, erzeugte Regalbilder mit bekanntem Inhalt | Bilder ansehen: sehen aus wie ein Regal, Titel sind erfunden | Erzeugung ist wiederholbar |
| 1.7 | `CLAUDE.md` um die echten Befehle ergänzen; Regeln je Ordner | – | – |
| 1.8 | Attrappen-Backend: beantwortet alle Aufrufe der API mit dem künstlichen Bestand, auch Fehler und Verzögerung auf Wunsch | Aufrufe im Browser zeigen Beispielbücher | besteht die Vertragstests |
| 1.9 | Vertragstests als eigene Testreihe, die gegen jedes Backend läuft | – | laufen gegen die Attrappe |
| 1.10 | Beispieldateien für den Abgleich: Änderungsdatei, Tabellenauszüge, Thumbnails aus dem künstlichen Bestand | – | passen zum Vertrag |
| 1.11 | Aufgezeichnete Bildfolgen aus künstlichen Regalen und Büchern für die Tests der Apps | Folgen ansehen | Erzeugung ist wiederholbar |

Die erzeugten Regalbilder aus 1.6 sind Programmausgabe und werden nicht eingecheckt, nur das Programm, das sie erzeugt.

## Phase 2: Fachlogik

Alles in `core/`, ohne Databricks, mit Tests gegen den künstlichen Bestand. Diese Phase braucht nichts von dir.

| Nr. | Paket | Wichtigste Tests |
| --- | --- | --- |
| 2.1 | Begriffe: Ausgabe, Exemplar, Standort, Aufnahme, Buchrücken, Status mit erlaubten Wechseln | unerlaubter Statuswechsel wird abgelehnt |
| 2.2 | ISBN: prüfen, 10 nach 13 umrechnen, Sprachgruppe ablesen | bekannte Prüfziffern, Tippfehler |
| 2.3 | Standort: QR-Inhalt lesen und prüfen, Sammlung abgleichen | fremde Sammlung führt zu Rückfrage |
| 2.4 | Umschrift Kyrillisch nach Latein und Suchschlüssel; Artikel je Sprache beim Vergleich ignorieren | „Достоевский“ und „Dostojewski“ finden einander |
| 2.5 | Anschlüsse als Schnittstellen: Bildmodell, Katalog, Bildspeicher, Tabellenspeicher; dazu je eine Attrappe für Tests | Attrappen liefern festgelegte Antworten |
| 2.6 | Antwortspeicher: Antwort je Bild, Modell und Prompt-Version nur einmal holen | zweiter Aufruf fragt das Modell nicht |
| 2.7 | Freistellen: Rahmen prüfen, ausschneiden, drehen, beide Leserichtungen | schräge und überlappende Rahmen |
| 2.15 | Erkennungsmodell für Buchrücken: gedrehte Rahmen; trainiert mit den erzeugten Regalbildern aus 1.6, deren Rahmen bekannt sind; eine Fassung für die Pipeline, eine für das Handy | Trefferquote der Rahmen auf zurückgelegten künstlichen Bildern |
| 2.16 | Nachtrainieren mit echten Fotos: Rahmen schlägt ein großes Modell vor, übernommen wird nur, was die Lesung bestätigt; Gewichte bleiben privat, bis geklärt ist, ob sie Bestandsdaten verraten | Vergleich vor und nach dem Nachtrainieren |
| 2.8 | Lesen: Antwort gegen Schema prüfen, einmal wiederholen, sonst leer | ungültige Antwort wird nie übernommen |
| 2.9 | Bestimmen: Sprache wählt Katalog, Kandidatenliste, Auswahl nur aus der Liste, Rückfall auf Open Library und Google Books | Modell nennt Titel außerhalb der Liste: wird verworfen |
| 2.10 | Kataloganschlüsse DNB und Open Library mit Abfragelimit | aufgezeichnete Antworten, Limit wird eingehalten |
| 2.11 | Zuordnung von Exemplaren nach Entscheidung 0014: gleiche Fotos, neue Aufnahme, unsicher | Neuberechnung mit verschobenen Rahmen behält jede Kennung |
| 2.12 | Stand aus Ereignissen berechnen: Reihenfolge des Eingangs, doppelte Kennungen, Korrektur schlägt KI | doppelt und vertauscht gesendet ergibt denselben Stand |
| 2.13 | Verkaufsweg aus Regeln in `config/` | jede Regel mit Beispiel; Buch ohne ISBN kommt in keine ISBN-Liste |
| 2.14 | Kostenbremse: Tageslimit, Warteschlange hält an | Limit erreicht: nichts geht verloren, nichts wird gefragt |

## Phase 3: Pilot

Ziel: Trefferquote je Sprache an echten Fotos. Der Bau wartet nicht darauf; der Pilot läuft, sobald die Fotos da sind, mit dem Stand der Pipeline, den es dann gibt.

| Nr. | Paket | Nachweis | Von dir |
| --- | --- | --- | --- |
| 3.1 | Standort ohne Etikett: Kasten und Boden ergeben sich aus der Reihenfolge der Fotos, Kasten für Kasten, Böden von oben nach unten | Zuordnung stimmt für den künstlichen Bestand | nichts |
| 3.2 | Stapellauf: Fotos aus einem Ordner, freistellen, lesen, bestimmen; Ergebnisse als Bronze und Silber | Zusammenfassung je Boden: gefunden, sicher, unsicher, unlesbar, Kosten | Termin B |
| 3.3 | Automatische Bewertung: zweite, unabhängige Lesung je Rücken und Abgleich mit dem Katalog; Ergebnis richtig, falsch, erfunden oder strittig. Die Prüfseite zeigt nur Streitfälle, höchstens 30, die aufschlussreichsten zuerst | an künstlichen Regalbildern mit bekanntem Inhalt stimmt die Bewertung | Termin C |
| 3.4 | Auswertung in `evals/`: je Sprache richtige Titel, erfundene Titel, übersehene Bücher, Kosten; Sicherheit des Modells gegen echte Trefferquote | Bericht auf einer Seite, mit dem Hinweis, dass die Quote geschätzt ist | nichts |
| 3.5 | Prompts in `prompts/` verbessern, jeweils mit Auswertung gegen die vorige Version | Vergleichstabelle alt gegen neu | – |
| 3.6 | Bulk-Probe: ein Kasten mit vielen überlappenden Einzelfotos, Ausrichtung und Zusammenführen nach Position | Buchzahl und Reihenfolge je Boden gegen die Einzelfotos desselben Kastens | Termin B |

Fotos und Bewertungen liegen im Bildspeicher der Entwicklungsumgebung, nie im Repository. Ein Fünftel der bewerteten Bücher wird zurückgelegt und für die Verbesserung der Prompts nicht angesehen. Sprachen mit weniger als 50 Büchern in den zehn Böden bekommen keine eigene Quote; ihre Fehler werden einzeln aufgelistet.

**Anpassung.** Claude folgt der Tabelle und berichtet:

| Ergebnis | Weg |
| --- | --- |
| mindestens 90 % richtig, höchstens 2 % erfunden | keine Anpassung |
| eine Sprache fällt durch | diese Sprache über Buch-Scan statt Regalfoto; zweites Modell vergleichen |
| Freistellen ist das Problem, Lesen nicht | mit echten Fotos nachtrainieren (2.16); vorübergehend Rahmen von Mistral |
| Bulk-Probe zählt falsch | Bulk-Modus in der App abschalten, bis das Ausrichten stimmt; Regalfoto je Boden bleibt |

Die Schwellenwerte aus dem Pilot kommen nach `config/`. Bis dahin gelten Annahmen. Die Grenzwerte für den Verkaufsweg werden aus den ersten echten Paketen nachgestellt.

## Phase 4: Pipeline auf Databricks

| Nr. | Paket | Nachweis | Tests |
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

| Nr. | Paket | Nachweis | Tests |
| --- | --- | --- | --- |
| 5.2 | `info`, Anmeldung, ein Zugang je Sammlung | falsche Sammlung wird abgelehnt | Vertragstests |
| 5.3 | `captures`: Aufnahmen annehmen, feste Kennung, Wiederaufnahme nach Abbruch | abgebrochener Upload setzt fort, kein doppeltes Foto | doppelter Upload |
| 5.4 | Schneller Weg: Regalfoto und Buch sofort lesen, Ergebnis nach Bronze, derselbe Code und Prompt wie die Pipeline | Foto hochladen, Rückmeldung in ein bis zwei Minuten | Pipeline fragt danach nicht erneut |
| 5.5 | `results` und `events`: Posteingang und Rückweg der Korrekturen | Korrektur senden, Ergebnis ändert sich; spätere KI-Antwort überschreibt sie nicht | doppelte und vertauschte Ereignisse |
| 5.6 | `changes` und `images`: Änderungsnummern je Sammlung, Thumbnails | – | Vertragstests |
| 5.7 | Betriebsdaten lassen sich aus den Tabellen neu aufbauen | Betriebsdatenbank leeren, App zeigt danach denselben Stand | Neuaufbau |

## Phase 6: Erfassungs-App, erste Version

| Nr. | Paket | Nachweis | Tests |
| --- | --- | --- | --- |
| 6.1 | Projekt mit gemeinsamen Modulen: API-Zugriff, lokale Datenbank, Gestaltung; Installationsdatei entsteht bei jeder Version, die App meldet neue Versionen selbst | App installieren und öffnen | Aufbau der Module |
| 6.2 | Anmeldung und aktive Sammlung, immer groß sichtbar; Zustand der Databricks App | gestoppte App wird angezeigt, nicht als Fehler | – |
| 6.3 | Standort setzen: QR je Kasten, Böden zählt die App mit; Etiketten zum Ausdrucken; Rückfrage bei fremder Sammlung | Etikett einer anderen Sammlung scannen: App fragt nach | QR-Fälle |
| 6.4 | Kamera: Foto sofort speichern, Hinweis bei Unschärfe und Dunkelheit ohne Sperre; erkannte Rücken werden im Bild markiert und gezählt | zehn Fotos hintereinander ohne Wartezeit | Schärfeprüfung mit Beispielbildern |
| 6.5 | Warteschlange: Upload im Hintergrund, Fortsetzen nach Netzausfall und Neustart, Ortsdaten entfernen | Flugmodus an, fotografieren, Handy neu starten, Flugmodus aus: alles kommt an | Netzausfall, Neustart, Dubletten |
| 6.6 | Posteingang je Boden: Zähler, Nachfoto zuerst, Boden mit einem Tipp freigeben | Boden erfassen, Rückmeldung erscheint, freigeben | Reihenfolge, offene Fragen bleiben |
| 6.7 | Korrigieren und bestätigen einzelner Ausgaben, Barcode nachscannen | falschen Titel korrigieren; bleibt nach neuem Lauf | Ereignisse |

## Phase 7: Verkauf

| Nr. | Paket | Nachweis | Tests |
| --- | --- | --- | --- |
| 7.1 | Gold Verkauf: Verkaufsweg mit Begründung je Buch aus Regeln in `config/` | Liste eines Kastens mit Weg und Grund | jede Regel mit Beispiel |
| 7.4 | ISBN-Listen in Blöcken zu 100, Pakete, Status „angenommen“ | Liste herunterladen und bei Sell4More einfügen | Blockgröße, keine ISBN doppelt |
| 7.5 | Verkauf in der App: Liste nach Kasten und Boden, Barcode scannen, Verkaufsweg von Hand ändern, Status setzen | ein Paket von der Liste bis „abgegeben“ durchspielen | Statuswechsel |
| 7.6 | Seite „Verkauf“ im Dashboard; Vorschlag, eine Gruppe nicht mehr zu scannen | Dashboard öffnen | Zahlen gegen Testdaten |
| 7.7 | Grenzwerte nachstellen: Ankaufsquote je Gruppe aus den Paketen, die du ohnehin einreichst | nach zwei Paketen ändern sich die Vorschläge | Rechnung mit Testdaten |

## Phase 8: Bulk-Modus und Buch-Scan

| Nr. | Paket | Nachweis | Tests |
| --- | --- | --- | --- |
| 8.1 | Abfahren: selbst auslösen bei genug Verschiebung, Bewegungsdaten mitschreiben, Warnung bei Tempo und Lücken | einen Kasten abfahren, Führung ist verständlich | aufgezeichnete Bildfolgen |
| 8.2 | Pipeline für Kästen: Böden erkennen, Einzelbilder ausrichten, Funde nach Position zusammenführen | Buchzahl je Boden stimmt mit deiner Zählung | Doppelexemplare und mehrbändige Werke bleiben getrennt |
| 8.3 | Rückmeldung je Kasten mit Lücken; Lücke als Regalfoto nachholen | Lücke wird gemeldet und lässt sich schließen | Zuordnung des Nachfotos |
| 8.4 | Erkennungsmodell am Handy: Buch und Seite, Schärfe, Spiegelung; hinter einer Schnittstelle | zehn Bücher scannen, ohne auf das Display zu sehen | aufgezeichnete Bildfolgen |
| 8.5 | Buch-Automatik: Seiten in beliebiger Reihenfolge, Barcode nebenbei, Ansagen, Ton, Überspringen | wie 8.4 | Ablauf als Zustandsfolge |
| 8.6 | Vorschau über Gemini Nano, nur wo vorhanden | Titel erscheint sofort; auf anderem Handy fehlt nur die Vorschau | Rückfall ohne Gemini Nano |
| 8.7 | Zuordnung eines Scans zu einem bereits erfassten Buch | Buch aus dem Regal scannen: kein zweites Exemplar | Zuordnungsfälle |

Für 8.4 wird zuerst ein fertiges Modell für Objekterkennung verwendet. Reicht es nicht, zeichnet die Erfassungs-App Trainingsbilder bei der normalen Nutzung des Buch-Scans mit manuellem Auslöser auf; sie bleiben privat. Ein eigener Termin dafür ist nicht nötig.

## Phase 9: Bibliothek, Daten und Plugin

| Nr. | Paket | Nachweis | Von dir |
| --- | --- | --- | --- |
| 9.1 | Gold Bibliothek: Cover, Klappentext, Themen je Angabe mit Quelle; eigenes Foto schlägt Netz; leer statt erfunden | zwanzig Bücher ansehen: Angaben stimmen, Quellen stehen dabei | – |
| 9.2 | Buchrücken für die Regalansicht: schärfste Aufnahme, entzerren, Helligkeit angleichen, Größenverhältnis halten | ein Boden als Bild: sieht aus wie das Regal | – |
| 9.3 | Thumbnails in zwei Größen, Name aus dem Inhalt; Änderungsnummern und Änderungsdatei | – | – |
| 9.4 | Plugin, Grundlage: Paket für die Prozessorfamilie des NAS, Datenbank, Start und Stopp | Paket meldet sich nach dem Start selbst | Termin G |
| 9.5 | Abgleich: stündlich Änderungsdatei lesen, nur Änderungen holen, „Jetzt abgleichen“, wöchentlicher Vollvergleich | Korrektur in Databricks erscheint nach dem Abgleich auf dem NAS | – |
| 9.6 | API des Plugins; besteht die Vertragstests aus 1.9 | – | – |
| 9.7 | Geräteschlüssel je Person, einzeln sperrbar | zweites Handy anmelden, wieder sperren | – |
| 9.8 | Rückweg: Korrekturen, Standort, Status und Scans als Dateien in den Eingangsordner | Korrektur am NAS überlebt den nächsten Abgleich | – |
| 9.9 | Nutzung: Lesestatus, Bewertung, Notizen, Schlagwörter je Person; tägliche Kopie in einen freigegebenen Ordner | Notiz anlegen, Kopie liegt am nächsten Tag im Ordner | Termin G |
| 9.10 | Sicherung von Originalfotos und Tabellen auf das NAS; Wiederherstellung | eine Sammlung in der Entwicklungsumgebung aus der Sicherung wiederherstellen | – |
| 9.11 | BOOKcook-Import: Profil, Vorschau, neu, gleich, widersprüchlich; unbekannte Spalten aufheben | deine Exportdatei einlesen, Vorschau stimmt | Termin G |
| 9.12 | BOOKcook-Export und weitere Formate: CSV, BibTeX, MARC; Test hin und zurück | Datei in BOOKcook einlesen | Termin G |

## Phase 10: Bibliotheks-App

| Nr. | Paket | Nachweis |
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

| Nr. | Paket | Nachweis |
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
| Welche Umbauten in Phase 4 bis 6 nötig sind | Zugriffstest |
| Ob der Bulk-Modus eingeschaltet bleibt | Pilot |
| Kataloge für Russisch und Spanisch | Paket 0.9 |
| Felder und Zeichensatz für BOOKcook | deiner Exportdatei |
| Ob das Plugin auf dem NAS oder auf einem Kleinrechner läuft | Paket 0.7 |
