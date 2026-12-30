# Konzept

**Kurzfassung:** Zwei Android-Apps: Die Erfassungs-App nimmt Kästen, Regalböden und einzelne Bücher auf und führt den Verkauf. Die Bibliotheks-App ist für den Alltag und hat nur einen einfachen Buch-Scan. Mistral liest, Databricks bestimmt und reichert an. Der Verkauf läuft direkt über Databricks. Für die Bibliothek holt sich ein Synology-Plugin die Daten in Intervallen und hält sie lokal. Zuerst kommt ein Pilot mit zehn Regalböden, dann Erfassung und Verkauf, danach die Bibliothek. Größtes offenes Risiko ist, ob die kostenlose Databricks-Version Mistral und die Buchkataloge erreicht.

Bauweise, Tests, Entwicklung mit Skills und Agents, Betrieb und Entscheidungen: [Architektur und Engineering](architektur.md)

## Ziel

Eine Erfassungs-App nimmt Regale auf, Mistral Large 4 liest die Buchrücken, Databricks macht daraus angereicherte Bucheinträge mit Standort. Darauf setzen zwei Endanwendungen auf:

| Endanwendung | Ergebnis | Nötige Genauigkeit |
| --- | --- | --- |
| Verkauf | Verkaufsweg je Buch, ISBN- und Paketlisten, Liste besonderer Bücher | Titel und Autor zum Vorsortieren, Barcode für den Preis |
| Bibliotheksverzeichnis | eigene Bibliotheks-App: Katalog mit Cover, Klappentext und Standort, Regalansicht, Leseliste | genaue Ausgabe; Korrekturen bleiben erhalten |

Eine Sammlung zum Auflösen und eine dauerhafte Sammlung sind unabhängige Datensätze. Sie nutzen dieselben Programme, teilen aber keine Daten.

## Ablauf

Jede Schicht baut auf der vorigen auf und lässt sich neu berechnen, ohne noch einmal zu fotografieren.

```mermaid
flowchart TB
  A["Erfassungs-App<br/>Kasten, Regalfoto, Buch"] --> B["Bronze: Rohdaten<br/>Fotos, Buchrücken, KI-Antworten"]
  B --> S["Silber: welches Buch genau<br/>Autor, Titel, Auflage, ISBN"]
  S --> GV["Gold Verkauf<br/>Verkaufsweg, ISBN-Listen"]
  S --> GB["Gold Bibliothek<br/>Cover, Klappentext, Themen"]
  S -. unsichere Fälle .-> A
  M["Mistral Large 4"] --> B
  M --> S
  K["Kataloge je Sprache"] --> S
  D["Buchdienste"] --> GB
  GV --> V["Verkauf<br/>in der Erfassungs-App"]
  GB --> L["Bibliothek<br/>eigene App, Synology"]
```

- **Freistellen:** Mistral Large 4 liefert je Buchrücken einen Rahmen, die Pipeline schneidet ihn aus und dreht ihn waagrecht. Schräg stehende Bücher prüft der Pilot gesondert.
- **Lesen:** Jeder freigestellte Rücken wird einzeln gelesen. Was unlesbar ist, bleibt leer; das Modell darf nichts ergänzen.
- **Bestimmen:** Je nach Sprache liefert ein passender Katalog mögliche Ausgaben, für deutsche Bücher die Deutsche Nationalbibliothek (DNB). Mistral wählt nur aus dieser Liste und begründet die Wahl.

## Zwei Handy-Apps

|  | Erfassungs-App | Bibliotheks-App |
| --- | --- | --- |
| Aufgabe | viele Bücher schnell aufnehmen, prüfen, verkaufen, Inventur | suchen, nachschlagen, am Regal stöbern, einzelne Bücher ergänzen |
| Aufnahme | ganzer Kasten, Regalfoto, Buch-Automatik | einfacher Buch-Scan |
| Backend | Databricks | Synology, ersatzweise Databricks |
| Nutzer | du | auch andere im Haushalt |
| Anspruch | Werkzeug, darf technisch sein | einfach und auf Dauer stabil |

Beide teilen sich Kamera, Barcode, API-Zugriff und Gestaltung als gemeinsame Module. Der folgende Teil beschreibt die Erfassungs-App; die Bibliotheks-App steht unter „Zwei Endanwendungen“.

Erfassen und Prüfen laufen unabhängig voneinander. Die Kamera wartet nie auf Netz, Upload oder Pipeline. „Backend“ meint die Gegenstelle der App: das Synology-Plugin oder eine Databricks App. KI ruft nur die Databricks App auf. Das Plugin reicht Scans der Bibliotheks-App unverändert an Databricks weiter.

| Modus | Gedacht für | Verarbeitung | Rückmeldung |
| --- | --- | --- | --- |
| Ganzer Kasten | erste Erfassung ganzer Räume | Databricks, alle Bilder eines Kastens parallel | je Kasten |
| Regalfoto | Nachfotos, kleine Regale | Databricks App, Foto für Foto | je Boden |
| Einzelnes Buch | unsichere, wertvolle und neue Bücher | Seiten und Barcode am Handy, Text in der Databricks App | je Buch |

### Erfassen: Regalfoto

1. **Standort setzen:** QR-Etikett am Regalboden scannen, zum Beispiel `sammlung-a/K03/B2`. Alle folgenden Fotos gehören zu diesem Boden.
2. **Fotografieren:** Das Foto wird sofort am Handy gespeichert, die Kamera ist gleich wieder bereit. Schärfe und Helligkeit prüft das Handy selbst, als Hinweis ohne Sperre.
3. **Hochladen:** läuft im Hintergrund aus einer Warteschlange und setzt nach Netzausfall oder Neustart fort. Mit Netz vor Ort kommen Rückmeldungen schon während der Erfassung.

### Erfassen: ganzer Kasten (Bulk-Modus)

Du fährst den Kasten Boden für Boden ab, wie bei einem Panorama. Verarbeitet wird erst, wenn der ganze Kasten erfasst und hochgeladen ist.

1. **Start:** Ein QR-Etikett je Kasten genügt. Die Böden erkennt die Pipeline an den Regalbrettern.
2. **Abfahren:** Die App löst selbst aus, sobald sich das Bild weit genug verschoben hat. Sie nimmt einzelne scharfe Fotos auf, kein Video, weil kleine Schrift sonst verwischt.
3. **Führung am Handy:** Die App zeigt an, was schon erfasst ist, und warnt bei zu schneller Bewegung oder Lücken.
4. **Abschluss:** Ein Tipp beendet den Kasten. Der Upload läuft im Hintergrund, der nächste Kasten kann sofort beginnen.

Die Bilder werden nicht zu einem Panorama verschmolzen, bevor sie gelesen werden. Beim Abfahren bewegt sich die Kamera seitlich, statt sich zu drehen; beim Verschmelzen entstehen dadurch leicht Doppelbilder und zerrissene Schrift. Gelesen wird aus den Einzelbildern, ein zusammengesetztes Bild dient nur der Regalansicht.

### Erfassen: einzelnes Buch (Automatik)

Du hältst ein Buch vor die Kamera und drehst es. Das Handy erkennt die Seiten, löst selbst aus und sagt, was noch fehlt.

1. **Buch erkennen:** Sobald ein Buch vollständig im Bild ist, beginnt ein neuer Eintrag.
2. **Seiten aufnehmen:** Vorderseite, Rücken und Rückseite in beliebiger Reihenfolge. Ausgelöst wird nur, wenn die Seite ruhig, scharf und ohne starke Spiegelung im Bild ist. Ein besseres Bild derselben Seite ersetzt das frühere.
3. **Barcode mitlesen:** Das Handy liest ihn nebenbei, damit steht die ISBN sofort fest.
4. **Anleiten:** Drei Symbole zeigen, welche Seiten fertig sind. Dazu kommen kurze Ansagen wie „Rückseite spiegelt, etwas kippen“ oder „Buchrücken fehlt noch“, damit du nicht auf das Display schauen musst.
5. **Abschließen:** Ein Ton bestätigt das fertige Buch, das nächste startet von selbst. Fehlende Seiten lassen sich überspringen, etwa bei Heften ohne Rücken.

- **Freie Hände:** Das Handy steht am besten in einem Ständer, dann hältst du das Buch mit beiden Händen.
- **Vorder- oder Rückseite:** Barcode und viel Text sprechen für die Rückseite. Bei alten Büchern ohne Barcode kann sich das Handy irren; die Pipeline korrigiert das beim Lesen.
- **Impressum als vierte Aufnahme:** Auflage und Jahr stehen meist nur innen. Bei Büchern ohne ISBN und möglichen Erstausgaben bittet die App darum.
- **Zuordnung:** Ein Scan aus dem Posteingang gehört zum bereits erfassten Buch. Sonst sucht die App am selben Standort nach einem Treffer und fragt bei Zweifeln nach, statt ein zweites Exemplar anzulegen.

### Prüfen

Ergebnisse kommen in einen Posteingang, sobald sie fertig sind, auch in anderer Reihenfolge als fotografiert. Während des Fotografierens zeigt nur ein Zähler neue Rückmeldungen an.

| Rückmeldung | Zielzeit | Was du tun kannst |
| --- | --- | --- |
| Foto unscharf oder zu dunkel | sofort, am Handy | gleich wiederholen oder ignorieren |
| Boden gelesen: 27 Bücher, 3 unsicher, 1 unlesbar | 1 bis 2 Minuten nach dem Upload | Boden nachfotografieren, solange du in der Nähe bist |
| Ausgabe bestimmt oder mehrere Vorschläge | wenige Minuten, sonst später | bestätigen, korrigieren oder Barcode scannen |
| Kasten gelesen: 6 Böden, 168 Bücher, 9 unsicher, Lücke auf Boden 4 | rund 10 Minuten nach dem Upload | Lücken als Regalfoto nachholen, Kasten freigeben |
| Buchseite fehlt, ist unscharf oder spiegelt | sofort, am Handy | Buch nach Ansage drehen oder Seite überspringen |

- **Reihenfolge im Posteingang:** Nachfotos zuerst, weil sie nur vor Ort gehen. Unsichere Ausgaben lassen sich auch später am Sofa klären, sofern kein Barcode nötig ist.
- **Sichere Treffer:** gelten ohne Bestätigung. Ein ganzer Boden lässt sich mit einem Tipp freigeben.
- **Nichts geht verloren:** Unbeantwortete Fragen bleiben offen und halten die übrigen Bücher nicht auf.
- **Korrekturen haben Vorrang:** Ein später eintreffendes KI-Ergebnis überschreibt keine bestätigte Angabe.

### Technik dahinter

**Ablauf für einen ganzen Kasten**

1. Die App lädt alle Bilder hoch und zuletzt eine Abschlussdatei mit Reihenfolge und Anzahl. Erst sie startet den Job, ein halber Kasten wird also nie verarbeitet.
2. Databricks verarbeitet die Bilder parallel: Buchrücken finden, freistellen, lesen. Wie schnell das geht, begrenzt vor allem das Anfragelimit von Mistral, nicht die Rechenleistung.
3. Danach führt ein gemeinsamer Schritt die Bilder zusammen. Durch die Überlappung ist jeder Buchrücken zwei- bis dreimal gelesen; stimmen die Lesungen überein, steigt die Sicherheit.
4. Doppelte Funde werden nach ihrer Position im Regal zusammengeführt, nicht nach dem Titel. Sonst verschwinden echte Doppelexemplare und mehrbändige Werke.
5. Dafür müssen die Einzelbilder zueinander ausgerichtet werden, über gemeinsame Bildpunkte und die Bewegungsdaten des Handys. Das ist der schwierigste Teil des Bulk-Modus. Der Pilot misst ihn eigens: Buchzahl je Boden gegen die Handzählung.

**Einzelaufnahmen, Rückstau und Fehler**

- **Schneller Weg für Regalfotos und einzelne Bücher:** Die Databricks App nimmt das Foto an, ruft Mistral direkt auf und schickt das Ergebnis an die App. Sie nutzt dafür denselben Code und dieselben Prompts wie die Pipeline. Dasselbe Ergebnis landet in Bronze; die Pipeline liest es von dort und fragt Mistral nicht noch einmal.
- **Gründlicher Weg:** Databricks übernimmt Silber und Gold. Neue Dateien erkennt es laut [Dokumentation](https://docs.databricks.com/jobs/file-arrival-triggers) nur etwa im Minutentakt, dazu kommt die Laufzeit. Für die erste Rückmeldung ist das zu träge.
- **Rückstau:** Fotografierst du schneller, als verarbeitet wird, wächst nur die Warteschlange. Jedes Foto hat eine feste Kennung, daher erzeugt ein wiederholter Upload keine Dubletten.
- **Fehler:** Fehlgeschlagene Schritte wiederholen sich automatisch. Erst nach mehreren Versuchen erscheint das Foto im Posteingang.
- **KI-Antworten nur einmal:** Jede Antwort liegt in Bronze unter Bild, Modell und Prompt-Version. Ein zweiter Lauf mit denselben drei Angaben verwendet sie wieder. Das gilt auch für Vorschläge des Agenten. Nur so bleibt ein Schritt wiederholbar, obwohl ein Modell nicht zweimal gleich antwortet.
- **Zwei Speicher:** Bronze, Silber und Gold liegen als Tabellen in Databricks. Die Databricks App führt daneben eine kleine PostgreSQL-Datenbank für den laufenden Betrieb: Aufträge, eingegangene Ereignisse und Rückmeldungen für den Posteingang. Die Pipeline übernimmt Ereignisse von dort nach Silber. Maßgeblich sind immer die Tabellen; die Betriebsdatenbank lässt sich aus ihnen neu aufbauen.

Beide Apps sind native Android-Apps, weil Kamera, Barcode und Hintergrund-Upload so am zuverlässigsten sind. Der Schlüssel für Mistral liegt im Backend, nicht in den Apps.

### Erkennung am Pixel 9

Das Pixel 9 hat eine TPU, aber eigene Modelle dürfen sie derzeit nicht nutzen: Googles [Tensor SDK](https://developers.google.com/edge/tensor-sdk/lgt-skill) unterstützt nur Tensor G5 und G6, also Pixel 10 und 11. Im Pixel 9 steckt der G4. Offen ist der Weg über Gemini Nano, das Google selbst auf dem Gerät betreibt.

| Aufgabe | Läuft auf | Warum |
| --- | --- | --- |
| Buch und Seite erkennen, Schärfe, Spiegelung | eigenes kleines Modell auf der GPU | muss im Live-Bild laufend mitrechnen |
| Barcode | fertige Bibliothek am Handy | schnell und ohne Netz |
| Vorder- oder Rückseite im Zweifel, Vorschau von Titel und Autor | Gemini Nano | ein Aufruf je Buch genügt, ohne Netz |
| Buchrücken eines Kastens lesen, Ausgabe bestimmen | Mistral | zu viele Bücher und Sprachen für das Handy |

- **Grenzen von Gemini Nano:** Es läuft laut [Google](https://developers.google.com/ml-kit/genai) nur, solange die App im Vordergrund ist, und mit einem Kontingent je App. Für den Bulk-Modus ist es deshalb ungeeignet.
- **Nur Vorschau:** Das Handy zeigt sofort einen vorläufigen Titel. Maßgeblich bleibt das spätere Ergebnis der Pipeline.
- **Andere Handys:** Die Bibliotheks-App läuft auch auf Geräten ohne Gemini Nano. Dort fehlt nur die Vorschau; der Titel kommt mit dem nächsten Abgleich.
- **Russisch:** In der [Sprachliste](https://developers.google.com/ml-kit/vision/text-recognition/v2/languages) der Google-Texterkennung fehlt Russisch. Kyrillische Titel liest daher Mistral.
- **Austauschbar:** Das eigene Modell liegt hinter einer Schnittstelle. Öffnet Google die TPU für den G4 oder kommt ein neueres Pixel, ändert sich nur der Rechenweg.

## Daten in drei Schichten

Bronze hält fest, was gesehen wurde. Silber sagt, welches Buch es ist. Gold bereitet es für den Zweck auf, und zwar je Sammlung anders: beim Auflösen als Verkaufsanalyse, sonst als Bibliothek.

Bronze und Silber sind für beide Sammlungen gleich aufgebaut, Gold nicht. Jede Sammlung hat ihre eigenen Tabellen, in einem eigenen Schema mit eigenem Bildspeicher. Es gibt keine gemeinsame Tabelle mit einer Spalte „Sammlung“. So kann keine vergessene Bedingung die Daten vermischen, und eine Sammlung lässt sich als Ganzes löschen.

| Schicht | Tabelle | Inhalt |
| --- | --- | --- |
| Bronze | `aufnahmen` | Kasten, Regalfoto oder Buch, Bilder in Reihenfolge, Bewegungsdaten, vollständig ja/nein |
| Bronze | `fotos` | Originalfoto, Standort, Aufnahmezeit, Prüfsumme gegen Dubletten |
| Bronze | `buchruecken` | freigestelltes Bild, Position im Foto, Rohantwort der KI, Modell- und Prompt-Version |
| Bronze | `buchseiten` | Vorderseite, Rücken, Rückseite, Impressum: Bild, Barcode, gelesener Text |
| Bronze | `importe` | Buchdaten aus BOOKcook, Zeile für Zeile, mit Datei und Profilversion; nur Bibliothek |
| Silber | `ausgaben` | Autoren, Übersetzer, Illustratoren, Titel, Originaltitel und Originalsprache, Reihe mit Bandnummer, Verlag, Auflage, Erscheinungs- und Druckjahr, ISBN, Sprache, Originalschreibweise, Umschrift, Katalognummer |
| Silber | `exemplare` | ein Eintrag je physischem Buch mit dauerhafter Kennung: Ausgabe, Sicherheit, Zustand, Status, Maße, signiert, Widmung |
| Silber | `standorte` | Raum, Kasten, Boden, Reihe, Position, gültig von/bis |
| Silber | `korrekturen` | bestätigte Angaben aus der App, haben immer Vorrang |
| Silber | `entscheidungen` | was ein Mensch festgelegt hat: vorgemerkt, Entscheidung zu einem besonderen Buch, vom Ankäufer angenommen ja/nein |
| Silber | `statusverlauf` | jeder Statuswechsel mit Zeitpunkt, Grundlage der Reports |
| Gold Verkauf | `verkauf` | Verkaufsweg mit Begründung, ISBN-Liste, Paket; „angenommen“ aus `entscheidungen` |
| Gold Verkauf | `besondere` | Art des Werts, Begründung mit Beleg, Sicherheit; deine Entscheidung aus `entscheidungen` |
| Gold Bibliothek | `buecher` | Cover, Klappentext, Autoreninfo, Themen, je Angabe mit Quelle |
| Gold Bibliothek | `bibliothek` | Suchindex und Regalansicht aller Bücher |
| Gold Bibliothek | `bilder` | Thumbnails von Cover und Buchrücken in zwei Größen |
| Betrieb | `auftraege` | Stand je Foto: Schritt, Versuche, Fehler, an die App gemeldet; in der Betriebsdatenbank der Databricks App |
| Nur Synology | `nutzung` | Lesestatus, Bewertung, Notizen und Schlagwörter je Person; nicht in Databricks |

- **Originalfoto behalten:** Nur mit dem Original lässt sich ein Buchrücken später besser freistellen.
- **Ausgabe und Exemplar trennen:** Zwei gleiche Bücher teilen sich Cover und Klappentext, haben aber eigene Standorte.
- **Standort mit Verlauf:** Wird ein Buch umgestellt, bleibt der alte Standort nachvollziehbar.
- **Gold enthält nichts Eigenes:** Alles, was ein Mensch eingibt, liegt in Silber. Gold lässt sich jederzeit löschen und neu berechnen.
- **Ein Exemplar behält seine Kennung:** Sie entsteht beim ersten Fund und ändert sich nie. Wird Silber mit neuem Prompt oder Zuschnitt neu berechnet, ordnet die Pipeline jeden Fund über Foto und Lage des Rahmens dem bestehenden Exemplar zu. Bei einer neuen Aufnahme desselben Bodens zählen Standort, Reihenfolge und gelesener Text. Was sich nicht sicher zuordnen lässt, kommt als Frage in den Posteingang und wird weder still neu angelegt noch still verschmolzen. Korrekturen, Entscheidungen und Notizen hängen an dieser Kennung.

## Sprachen

Der Bestand enthält Deutsch, Englisch, Französisch, Italienisch, Russisch, Spanisch und weitere Sprachen. Lesen ist dabei das kleinere Problem: Mistral führt diese sechs als [unterstützte Sprachen](https://docs.mistral.ai/resources/languages). Schwieriger ist die genaue Ausgabe, denn die DNB deckt vor allem deutschsprachige Bücher ab.

| Sprache | Erste Quelle | ISBN beginnt mit |
| --- | --- | --- |
| Deutsch | [DNB](https://www.dnb.de/EN/sru) | 978-3 |
| Englisch | [Open Library](https://openlibrary.org/dev/docs/api/covers) | 978-0, 978-1 |
| Französisch | [Nationalbibliothek BnF](https://www.bnf.fr/fr/service-sru-catalogue-general-de-la-bnf) | 978-2 |
| Italienisch | [Verbundkatalog SBN](https://alphabetica.it/en-US/web/opacsbn/accesso-z39.50-a-opac-sbn) | 978-88 |
| Spanisch | noch offen; im Pilot die spanische Nationalbibliothek (BNE) prüfen | 978-84 für Spanien |
| Russisch | [FantLab](https://api.fantlab.ru/search-editions?q=9785170800858), Schwerpunkt Fantastik, daher Abdeckung im Pilot messen; zusätzlich den Katalog der Russischen Staatsbibliothek prüfen; Rest von Hand über Ozon | 978-5 |

- **Reihenfolge:** Die KI erkennt die Sprache am Buchrücken, danach fragt die Pipeline den passenden Katalog ab. Bei keinem Treffer folgen Open Library und Google Books.
- **Leserichtung:** Englische Rücken laufen meist von oben nach unten, französische oder italienische oft umgekehrt. Das Freistellen prüft beide Richtungen.
- **Kyrillisch:** Gespeichert wird die Originalschreibweise und zusätzlich eine lateinische Umschrift. Sonst findet die Suche „Достоевский“ und „Dostojewski“ nicht zusammen.
- **Originalsprache behalten:** Titel und Klappentext bleiben im Original. Eine deutsche Kurzfassung ist ein eigenes, als KI markiertes Feld.
- **Russische Bücher ohne Katalogtreffer:** Viele findet man nur auf Ozon. Eine offizielle Schnittstelle für fremde Angebote gibt es nicht, und die Seite wehrt automatische Abfragen ab. Zuerst liefert daher der Buch-Scan die Angaben aus Impressum und Rückseite. Fehlt noch etwas, öffnet die App die Ozon-Suche mit ISBN oder Titel. Ein Screenshot der Produktseite, an die App geteilt, wird wie ein Buchfoto gelesen und mit Quelle „Ozon“ gespeichert.

## Anreicherung

Erste Quelle ist der Buch-Scan: Er zeigt das Cover und meist auch den Klappentext genau der Ausgabe, die du besitzt. Online-Quellen füllen Lücken, denn von den geprüften nennt nur die BnF ihre Cover ausdrücklich wiederverwendbar. Voll angereichert wird nur eine dauerhafte Sammlung.

| Angabe | Quelle | Einschränkung |
| --- | --- | --- |
| Autoren, Verlag, Auflage, Jahr, ISBN | [DNB](https://www.dnb.de/EN/sru) | für andere Sprachen der jeweilige Katalog, siehe Sprachen |
| Cover | [Open Library](https://openlibrary.org/dev/docs/api/covers) | per ISBN 100 Abrufe je 5 Minuten, nicht für Massendownloads gedacht |
| Cover aus dem DNB-Katalog | [VLB](https://www.dnb.de/EN/catalogueimage) | Weiterverwendung nur über das Verzeichnis lieferbarer Bücher (VLB) klären |
| Klappentext | [Google Books](https://developers.google.com/books/terms?hl=de) | Regeln zum Speichern noch zu prüfen |
| Cover und Klappentext | Buch-Scan mit der App | nur für einzeln gescannte Bücher, dafür die echte Ausgabe |
| Cover französischer Bücher | BnF | per Schnittstelle abrufbar, nicht für jedes Buch vorhanden |

Fehlt ein Klappentext, bleibt das Feld leer. Eine KI-Zusammenfassung ist nur aus vorhandenem Quelltext erlaubt und wird als solche markiert.

## Zwei Endanwendungen

Jede Endanwendung arbeitet mit ihrer eigenen Sammlung.

|  | Sammlung zum Auflösen | Dauerhafte Sammlung |
| --- | --- | --- |
| Zweck | auflösen | dauerhaft führen |
| App | Erfassungs-App mit Verkauf | Bibliotheks-App; Erfassungs-App für Ersterfassung und Inventur |
| Daten | nur in Databricks, nie auf dem Synology | in Databricks, Kopie auf dem Synology |
| Gold-Layer | Verkaufsanalyse: Verkaufsweg, ISBN-Listen, Pakete, besondere Bücher | Bibliothek: Cover, Klappentext, Themen, Regalansicht |
| Status je Buch | offen, zurückgehalten, verkaufen, Antiquariat, spenden, entnommen, abgegeben | vorhanden, abgegeben |
| Am Ende | wird als Ganzes gelöscht, nach ausdrücklicher Freigabe | bleibt |

- **Kein Vergleich über Sammlungen hinweg:** Suche, Dubletten, Inventur und Kennzahlen gelten immer für genau eine Sammlung.
- **Direkt in die Verkaufsanalyse:** Jedes beim Auflösen erfasste Buch bekommt ohne Vorauswahl einen Verkaufsweg und wird zugleich auf besonderen Wert geprüft. Nimmst du eines heraus, setzt du es auf „entnommen“, dann fällt es aus der Analyse.
- **Schutz vor Verwechslung:** Die Erfassungs-App zeigt die aktive Sammlung immer groß an. Jedes QR-Etikett enthält die Sammlung; passt es nicht zur aktiven, fragt die App nach, bevor sie speichert.
- **Abgegebene Bücher:** Sie verschwinden aus der Ansicht. Es gibt kein Archiv mit Käufern oder Preisen, nur einen Vermerk, damit eine Inventur sie nicht als fehlend meldet. Verleih ist nicht vorgesehen.

### Bibliotheksverzeichnis

Die Bibliotheks-App ist eine eigene, schlanke App mit den üblichen Funktionen einer Bibliothekssoftware, auch ohne Netz.

| Bereich | Funktionen |
| --- | --- |
| Katalog | Suche nach Titel, Autor, Sprache, Thema, ISBN und Standort, in Originalschrift und Umschrift; filtern und sortieren |
| Buchseite | Cover, Klappentext, Ausgabe, Standort mit Regalfoto, eigene Notizen |
| Regalansicht | die gescannten Buchrücken in echter Reihenfolge, wie im Regal |
| Lesen | Leseliste, gelesen, Bewertung, Wunschliste |
| Ordnen | Schlagwörter, Sammlungen, Reihen, Buch an anderen Standort stellen |
| Bearbeiten | Angaben korrigieren, Buch von Hand anlegen, Status ändern |
| Import und Export | BOOKcook in beide Richtungen (Pflicht); Export zusätzlich als CSV, BibTeX und MARC |

**Echte Buchrücken:** Die Regalansicht zeigt nur gescannte Rücken, nie gezeichnete oder von der KI erzeugte. Dazu bereitet die Pipeline jeden Scan auf:

- Aus mehreren Aufnahmen desselben Rückens nimmt sie die schärfste ohne Spiegelung.
- Sie entzerrt das Bild und gleicht Helligkeit und Farbton innerhalb eines Bodens an.
- Höhe und Breite bleiben im Verhältnis zu den Nachbarbüchern, damit das Regal echt aussieht.
- Fehlt ein Rücken, bleibt eine Lücke mit Hinweis „Rücken scannen“. Das Original bleibt immer unverändert erhalten.

Drei Funktionen rund um das Scannen:

- **Einfacher Buch-Scan:** Barcode scannen, Standort wählen, fertig. Dazu je ein Foto von Vorderseite und Buchrücken, ohne Barcode auch vom Impressum. Das Buch steht sofort im Katalog, mit eigenem Coverfoto und dem Titel, den das Handy erkennt. Das Plugin schickt neue Scans gleich an Databricks; Autor, Verlag, Auflage und Klappentext kommen mit einem der nächsten Abgleiche.

* **Habe ich das schon?** Barcode im Geschäft oder am Flohmarkt scannen, die App antwortet sofort aus dem Katalog am Handy.
* **Inventur:** Einen Kasten mit der Erfassungs-App erneut abfahren. Die Pipeline vergleicht mit dem Bestand und meldet fehlende, neue und falsch eingestellte Bücher.

**Datenhaltung:** Der Katalog liegt als Kopie am Handy, damit Suche und Regalansicht auch ohne Verbindung funktionieren. Änderungen an der Bibliothek gehen an das Synology-Plugin, Verkauf und Erfassung an Databricks.

### Import und Export für BOOKcook

[BOOKcook](https://www.xlmsoft.de/bookcook-buecherverwaltung-pro.php) ist eine Bücherverwaltung für Windows. Der Austausch läuft über Dateien, denn eine Schnittstelle ist nicht dokumentiert. Belegt sind ein Textexport aller Daten und ein [CSV-Import mit Semikolon und Feldnamen in der ersten Zeile](https://www.max-mg.de/800_Bucher_anlegen_in_BOOKcook_PRO.pdf). Beides gehört zur Bibliothek, nicht zum Verkauf.

**Import**

1. Die Exportdatei kommt über die Bibliotheks-App oder einen Ordner auf dem Synology herein. Das Original bleibt unverändert gespeichert.
2. Das Plugin ordnet die Spalten nach einem Profil zu. Buchdaten gehen an Databricks, Lesestatus, Bewertung und Notizen bleiben auf dem Synology.
3. Die Pipeline sucht vorhandene Bücher zuerst über die ISBN, dann über Titel und Autor. Neue Bücher werden wie ein Scan angereichert.
4. Der Posteingang zeigt vor dem Übernehmen, was neu, gleich oder widersprüchlich ist. Bestätigte Angaben werden nie still überschrieben.

**Export**

1. Das Plugin erzeugt die Datei aus der lokalen Datenbank, für alle Bücher oder den aktiven Filter.
2. Spalten, Reihenfolge und Zeichensatz kommen aus demselben Profil wie beim Import.
3. Cover liegen in einem eigenen Ordner bei. Ob BOOKcook sie beim Import zuordnet, muss ein Test zeigen.

**Regeln**

- **Profil statt Code:** Die Zuordnung der Felder steht in einer eigenen Datei, weil sich Felder in BOOKcook umbenennen lassen. Unbekannte Spalten werden gemeldet und aufgehoben, nicht verworfen.
- **Wiederholbar:** Dieselbe Datei zweimal einzulesen, erzeugt keine doppelten Bücher.
- **Hin und zurück ohne Verlust:** Ein automatischer Test exportiert, importiert und vergleicht. Felder ohne Platz in BOOKcook, etwa Regalfoto und Buchrücken, listet der Export auf.
- **Kyrillisch:** Ob BOOKcook UTF-8 liest, ist offen. Falls nicht, steht im Export die lateinische Umschrift.

### Was wir von Colophon übernehmen

Das offene Projekt [lakisan1/Colophon](https://github.com/lakisan1/Colophon) verwaltet ebenfalls gedruckte Bücher. Übernommen werden Ideen, kein Code.

| Idee dort | Umsetzung hier |
| --- | --- |
| Drei Zoomstufen, Buchrücken antippen dreht zum Cover | gleich, aber mit den gescannten Buchrücken |
| Regalabschnitte nach Genre | virtuelle Regale: echte Rücken nach Autor, Thema, Sprache oder Farbe sortiert, zusätzlich zum echten Standort |
| Warnung bei Dubletten, ohne zu blockieren | gleich; Artikel wie „Der“, „The“ oder „Les“ zählen beim Vergleich nicht, je Sprache |
| Eine Suche über alles, Filter bleiben beim Wechsel erhalten | gleich; der Export folgt dem aktiven Filter |
| Filter „ohne Raum“ | Filter „ohne Standort“, „ohne Rücken“ und „ohne Cover“ |
| ISBN immer in einer einheitlichen 13-stelligen Form | gleich; alte 10-stellige werden umgerechnet |
| Eigenes Foto schlägt Cover aus dem Netz | gleich |
| Fehlende Bilddatei wird gemeldet | Prüfung beim wöchentlichen Vollvergleich |
| Künstlicher Beispielbestand | Testdaten für das öffentliche Repository |

Nicht übernommen: gezeichnete Buchrücken, Verleih, Verkauftes mit Preisen und die Weboberfläche.

### Verkauf

Der Verkauf an momox (medimops) und andere läuft direkt über Databricks. Dort liegen Vorschläge, gescannte ISBNs und Pakete; die Erfassungs-App ist die Bedienung dazu. Die ISBN-Listen gibt Databricks fertig in Blöcken zu 100 aus. Das Einreichen beim Ankäufer bleibt Handarbeit, solange keine Schnittstelle geprüft ist. Die Regeln für den Verkaufsweg liegen in einer Konfigurationsdatei, getrennt vom Code. Die Grenzwerte legt der Pilot fest.

| Merkmal | Weg |
| --- | --- |
| ISBN wahrscheinlich, neueres Sach- oder Fachbuch | scannen, dann momox, rebuy oder Studibuch |
| ISBN wahrscheinlich, Belletristik | scannen; bei schwachem Preis Bookbot |
| Älter als etwa 1970, Kunstband, Sammlung, Erstausgabe möglich | Antiquariat ansehen lassen |
| Altes Lexikon, Buchclub-Ausgabe, sichtbar beschädigt | spenden oder Altpapier |
| Fremdsprachig mit ISBN | wie deutsche Bücher scannen; momox und Bookbot nehmen auch andere Sprachen |
| Fremdsprachig ohne ISBN, etwa ältere sowjetische Ausgaben | Antiquariat mit passendem Schwerpunkt, sonst spenden |

### Besondere Bücher

Eine eigene Liste sammelt Bücher, die allgemein als besonders gelten, unabhängig vom Besitzer: zentrale Werke, außergewöhnlich gute Bücher, gesuchte Ausgaben. Persönlicher Wert wie Widmungen oder Erinnerungen spielt keine Rolle. Die Liste entsteht aus denselben Daten wie die Verkaufsanalyse, nennt zu jedem Buch den Grund und wartet auf deine Entscheidung.

| Art des Werts | Hinweise | Woran erkennbar |
| --- | --- | --- |
| Zentrales Werk | Klassiker, Hauptwerk eines Autors, Standardwerk eines Fachs | Titel und Autor; viele Auflagen und Übersetzungen im Katalog |
| Herausragend | ausgezeichnet, maßgebliche Ausgabe oder Übersetzung | Preise und Nachweise mit Quelle |
| Bibliophil | Erstausgabe, signiert, nummeriert, besonderer Einband, bekannte Illustratoren | Rücken, Katalogdaten; sicher erst im Impressum |
| Historisch | hohes Alter, Exil- oder Untergrunddruck, Zeitdokument | Jahr, Verlag, Ort |
| Selten | wenige oder keine Treffer in den Katalogen | Katalogabfrage; kann auch ein Lesefehler sein |
| Zusammenhang | vollständige Reihe, Werkausgabe | Nachbarn im Regal |
| Geld | Antiquariat zahlt vermutlich mehr als ein Ankäufer | Vergleichsangebote, von Hand geprüft |

1. **Vormerken:** Regeln und Mistral schlagen Bücher vor, jeweils mit Grund und Beleg. Eine Punktzahl allein reicht nicht, und einen Geldwert schätzt die KI nicht.
2. **Zurückhalten:** Ein vorgemerktes Buch kommt in keine ISBN-Liste und kein Paket, bis du entschieden hast. Dasselbe gilt für jedes Buch, dessen Prüfung auf besonderen Wert noch nicht abgeschlossen ist, und für Bücher ohne bestimmte Ausgabe. Gesperrt ist also der Normalzustand, freigegeben wird erst nach der Prüfung.
3. **Entscheiden:** Die App zeigt die Liste nach Kasten und Boden sortiert, mit Grund und Beleg. Du entscheidest anhand der Liste: behalten, Antiquariat, Archiv oder Bibliothek anbieten, doch verkaufen.

- **Zeit geht vor:** Die Regeln merken eng vor, also lieber wenige, gut begründete Treffer. Dass dabei einzelne besondere Bücher durchrutschen, ist hingenommen.
- **Kein Aufschlagen:** Kein Buch wird vor dem Verkauf durchgeblättert. Was nur innen steht, etwa Signatur oder Auflage, bleibt unbemerkt, außer du scannst ein Buch von dir aus einzeln.
- **Selbst vormerken:** Fällt dir beim Fotografieren etwas auf, genügt ein Tipp. Dein Eintrag schlägt jede Regel.
- **Kontrolle:** Eine Stichprobe von 50 nicht vorgemerkten Büchern wird anhand von Titel und Autor geprüft. Sie zeigt, wie viel durchrutscht.

## Reports auf Databricks

Wenige Kennzahlen als Databricks-Dashboard, eine Seite je Endanwendung und eine für die Pipeline. Gehandelt wird in der App.

| Seite | Frage | Kennzahl |
| --- | --- | --- |
| Verkauf | Wie weit ist die Auflösung? | Bücher übrig je Kasten |
| Verkauf | Wo bleiben Bücher hängen? | Anzahl je Schritt, von erfasst bis abgegeben |
| Verkauf | Lohnt sich das Scannen noch? | Ankaufsquote je Gruppe, etwa ältere Belletristik |
| Bibliothek | Was besitze ich? | Bestand nach Sprache, Thema und Jahr |
| Bibliothek | Was ist doppelt oder unvollständig? | Dubletten, Bücher ohne Cover oder sichere Ausgabe |
| Pipeline | Kann ich den Zahlen trauen? | Trefferquote je Sprache, offene Prüfungen, KI-Kosten |
| Verkauf | Was ist besonders? | vorgemerkte Bücher je Art des Werts, davon noch nicht entschieden |

Sinkt die Ankaufsquote einer Gruppe unter den Grenzwert, schlägt der Report vor, sie nicht mehr zu scannen.

## Eine API, zwei Backends

Databricks ist Pipeline, Kennzahlen und Gegenstelle für Erfassung und Verkauf. Das Synology-Plugin ist die Gegenstelle für die Bibliothek. Beide Apps sprechen dieselbe API. Dadurch kann die Bibliotheks-App bei Bedarf auch auf Databricks umgestellt werden.

```mermaid
flowchart TB
  LB["Bibliotheks-App"] <--> API["Gemeinsame API, Version 1"]
  EB["Erfassungs-App"] <--> API
  API <--> P["Synology-Plugin<br/>läuft dauerhaft"]
  API <--> DA["Databricks App<br/>läuft nur bei Bedarf"]
  DA <--> DB["Bronze, Silber, Gold<br/>Pipeline und Reports"]
  DB -- "in Intervallen: Daten, Bilder" --> P
  P -- "zurück: Korrekturen, Scans" --> DB
```

|  | Databricks App | Synology-Plugin |
| --- | --- | --- |
| Zuständig für | Erfassen, Prüfen, Verkauf | Bibliothek: Katalog, Regalansicht, Leseliste |
| Datenstand | immer aktuell | Stand des letzten Abgleichs |
| Laufzeit | nur bei Bedarf; Free Edition stoppt sie nach [24 Stunden](https://learn.microsoft.com/en-us/azure/databricks/getting-started/free-edition-limitations) | dauerhaft |
| Braucht die andere Seite | nein, der Verkauf läuft ganz ohne Synology | nur für den Abgleich |

Der 24-Stunden-Stopp ist akzeptiert: Vor dem Erfassen oder Verkaufen wird die Databricks App gestartet, die Erfassungs-App zeigt ihren Zustand an. Die Bibliotheks-App lässt sich in den Einstellungen auf Databricks umstellen, etwa unterwegs ohne VPN. Dann sind Suche und Korrekturen möglich, Notizen und Lesestatus warten am Handy bis zum nächsten Kontakt mit dem Synology.

### Synology-Plugin

- **Form:** ein natives DSM-Paket ohne Container. Es besteht aus einem einzigen Programm mit SQLite-Datenbank und braucht keine weitere Software auf dem NAS. So arbeiten auch andere native Pakete, etwa Tailscale.
- **Abgleich in Intervallen:** Das Plugin holt die Daten ab, Databricks muss das NAS nie erreichen. Das funktioniert auch ohne Freigabe im Router.
- **Sparsam fragen:** Die Pipeline schreibt nach jedem Lauf eine kleine Datei mit der letzten Änderungsnummer. Das Plugin liest sie stündlich und holt nur dann Daten, wenn sich etwas geändert hat. Zusätzlich gibt es „Jetzt abgleichen“.
- **Nur Änderungen:** Geholt wird, was seit der letzten Nummer neu, geändert oder gelöscht ist. Einmal pro Woche prüft ein Vollvergleich, ob etwas fehlt.
- **Bilder:** Databricks erzeugt Thumbnails von Cover und Buchrücken in zwei Größen. Der Dateiname ergibt sich aus dem Inhalt, daher wird jedes Bild nur einmal übertragen. Bei 3.000 Büchern sind das grob einige hundert Megabyte.
- **Rückweg nur für Korrekturen und neue Scans:** Berichtigte Angaben, Standort und Status gehen an Databricks, sonst überschreibt sie der nächste Abgleich. Notizen und Lesestatus bleiben auf dem Synology.
- **Sicherung:** Auf Wunsch holt das Plugin auch Originalfotos und alle Tabellen. Das ist ratsam, weil Databricks länger ungenutzte Free-Edition-Konten löschen darf.
- **Eigene Daten sichern:** Notizen, Lesestatus und Bewertungen gibt es nur auf dem NAS. Das Plugin legt davon täglich eine Kopie in einen freigegebenen Ordner, den die Datensicherung des NAS mitnimmt.
- **Zugang zu Databricks:** Das Plugin verwendet einen eigenen Zugang, der nur das Schema der Bibliothek lesen und nur in deren Eingangsordner schreiben darf. Ob die Free Edition einen so engen Zugang erlaubt, klärt der Zugriffstest.
- **Rückweg als Dateien:** Korrekturen und Scans legt das Plugin als Dateien in den Eingangsordner. Die Pipeline übernimmt sie beim nächsten Lauf.
- **Bewusst einfach:** Das Plugin speichert, gleicht ab und liefert aus. KI, Buchbestimmung und Bildverkleinerung laufen in Databricks, damit auch ein schwaches NAS genügt.

Das Plugin liest direkt über die [SQL-Schnittstelle](https://docs.databricks.com/gcp/en/dev-tools/sql-execution-tutorial) und die Dateischnittstelle von Databricks, nicht über die Databricks App. Der 24-Stunden-Stopp betrifft den Abgleich dadurch nicht.

### Regeln für die API

| Aufruf | Zweck |
| --- | --- |
| `GET /v1/info` | welches Backend, wie aktuell, welche Funktionen |
| `GET /v1/changes?since=…` | neue, geänderte und gelöschte Einträge |
| `POST /v1/events` | Änderungen aus der App: Notiz, Lesestatus, Korrektur, Status |
| `POST /v1/captures` | Aufnahmen hochladen: Kasten, Regalfoto oder Buch |
| `GET /v1/results?since=…` | Rückmeldungen für den Posteingang |
| `GET /v1/images/{hash}` | Thumbnail in gewünschter Größe |
| `POST /v1/imports` | Datei einlesen, zuerst nur als Vorschau; nur Synology |
| `GET /v1/exports/{profil}` | Datei für BOOKcook oder andere Programme; nur Synology |

1. **Ein Vertrag:** Eine gemeinsame Beschreibung legt die API fest. Jedes Backend muss die automatischen Tests für alle Funktionen bestehen, die es anbietet.
2. **Fähigkeiten statt Sonderfälle:** Die App fragt über `info`, was das Backend kann. Sie enthält keine Abfragen wie „wenn Synology, dann“.
3. **Änderungen als Ereignisse:** Jede Änderung hat eine eigene Kennung. Sie darf doppelt oder über beide Backends ankommen und zählt trotzdem nur einmal.
4. **Eine Nummerierung:** Änderungsnummern für den Katalog vergibt nur Databricks, je Sammlung getrennt; sie passen daher auf beiden Seiten. Notizen und Lesestatus nummeriert das Synology selbst. Die App behält eigene Änderungen, bis die zuständige Seite sie bestätigt. Ein Wechsel des Backends verliert so nichts.
5. **Konflikte:** Bei Notizen und Angaben gilt die jüngste Änderung je Feld. „Jüngste“ heißt: zuletzt bei der zuständigen Seite eingegangen. Die Uhr des Handys entscheidet nicht. Bestätigte Angaben schlagen immer die KI.
6. **Anmeldung getrennt:** Das Plugin gibt jedem Gerät einen eigenen Schlüssel und ordnet es einer Person zu; Lesestatus und Bewertung gelten je Person. Die Databricks App verlangt eine [OAuth-Anmeldung](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/connect-local); ob das vom Handy aus und für Uploads im Hintergrund geht, klärt der Zugriffstest.
7. **Ein Zugang, eine Sammlung:** Jeder Schlüssel gilt für genau eine Sammlung. Das Synology und die Bibliotheks-App können andere Sammlungen gar nicht lesen.

## Databricks und Mistral

Databricks hostet laut [Dokumentation](https://docs.databricks.com/aws/en/large-language-models/ai-query) kein Mistral-Modell. Mistral Large 4 wird daher über die Mistral-API angebunden. Das ist der erste technische Test, weil die kostenlose Free Edition den Internetzugriff einschränkt.

| Punkt | Stand laut Dokumentation | Folge für das Konzept |
| --- | --- | --- |
| Anbindung | Databricks erlaubt [eigene Anbieter](https://docs.databricks.com/aws/en/ai-gateway/model-provider-services) mit Adresse und Schlüssel | das Backend ruft Mistral für die schnelle Rückmeldung direkt auf; für Bulk-Modus, Silber und Gold muss Databricks Mistral selbst erreichen |
| Internetzugriff | [Free Edition](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations): nur freigegebene Domains, ohne Liste | Mistral, Kataloge und Buchdienste einzeln prüfen |
| Kontingent | Free Edition: bei Überschreitung Stopp für den Tag, in Extremfällen für den Monat | in Etappen verarbeiten, Fortschritt speichern |
| Nutzung | Free Edition: nur nicht kommerziell | für den Privathaushalt gedacht |
| Bilder | [Mistral](https://docs.mistral.ai/resources/known-limitations): 20 MB je Bild, PNG, JPEG, WebP oder GIF; große Bilder werden verkleinert | Böden in Ausschnitten senden, Rücken einzeln lesen |

**KI-Kosten:** grob 5 bis 15 US-Dollar für 3.000 Bücher. Annahmen: [0,70 US-Dollar je Million Eingabe-Token und 2,10 US-Dollar je Million Ausgabe-Token](https://openrouter.ai/mistralai/mistral-large-4-0), rund 1.500 Eingabe- und 300 bis 1.500 Ausgabe-Token je Buch. Im Bulk-Modus ist es wegen der Überlappung etwa das Zwei- bis Dreifache. Databricks-Kosten sind nicht enthalten.

**Lokal betreiben:** Die Gewichte von Mistral Large 4 sind offen, das Modell ist mit rund einer Billion Parametern aber zu groß für einen Heimserver. Die Modellanbindung bleibt deshalb austauschbar, damit später ein kleineres lokales Modell passt.

**Größe:** 3.000 Bücher sind rund 120 Regalfotos oder einige hundert Bilder im Bulk-Modus. Databricks ist dafür technisch nicht nötig. Die Logik liegt daher in einem normalen Python-Paket, das auch ohne Databricks läuft.

## Grenzen

Die Pipeline sortiert vor, sie ermittelt keine verbindlichen Verkaufspreise.

- **Ausgabe:** Am Buchrücken steht keine ISBN. Bei mehreren Ausgaben entscheidet erst der Barcode.
- **Zustand:** Vergilbung, Widmungen und Wasserschäden sind am Rücken kaum zu sehen. Aufgeschlagen wird kein Buch; den Zustand innen beurteilt erst der Ankäufer.
- **Preise:** Ob ein Ankäufer eine Preisschnittstelle anbietet, ist nicht geprüft. Vorgesehen ist der Vergleich über [Sell4More](https://sell4more.de/), per Scan oder mit Listen bis 100 EANs.
- **Lücken:** Hefte ohne Rückentext, quer liegende Stapel und zweite Reihen brauchen eigene Fotos.
- **Handarbeit bleibt:** Jedes Buch, das verkauft wird, nimmst du ohnehin in die Hand, um den Barcode zu scannen. Die Pipeline spart Arbeit bei den Büchern, die gar nicht erst gescannt werden, und liefert Überblick, Standort und die Liste besonderer Bücher.

## Umsetzung

Der Pilot braucht noch keine App: Zehn Regalböden mit der normalen Kamera zeigen, ob das Lesen funktioniert.

1. **Zugriff testen:** Alles, worauf der Aufbau ruht, einmal von Hand durchspielen, siehe Liste unten.
2. **Pilot:** Zehn unterschiedliche Böden, etwa 250 Bücher. Sprachen, die eine eigene Aussage bekommen sollen, brauchen mindestens 50 Bücher; dafür kommen bei Bedarf weitere Böden dazu. Freistellen, lesen, bestimmen und von Hand prüfen. Einen Kasten zusätzlich im Bulk-Modus nachstellen und Zeit, Trefferquote und Buchzahl je Boden vergleichen.
3. **Entscheidung:** Vorschlag für die Schwelle: über alle Bücher mindestens 90 % der Titel richtig und höchstens 2 % erfundene Titel. Je Sprache gilt dieselbe Schwelle ab 50 Büchern. Darunter werden die Fehler einzeln aufgelistet und von Hand beurteilt, weil ein einzelnes Buch dort schon mehrere Prozentpunkte ausmacht.
4. **Stichprobe Verkauf:** 50 Bücher aus dem Pilot scannen. Ankaufsquote und angebotene Preise setzen die Grenzwerte der Zuteilung. Dabei die Zeit je Buch stoppen, mit Vorsortierung und ohne, damit der Nutzen der Vorsortierung als Zahl vorliegt.
5. **Erfassungs-App, erste Version:** Standort, Foto, Warteschlange und Rückmeldung je Boden. Als Backend zuerst die Databricks App, die gemeinsame API steht aber von Beginn an. Bewährt sich der Bulk-Modus im Pilot, kommt er gleich mit, weil er am meisten Zeit spart. Das Bestätigen einzelner Ausgaben und der Buch-Scan folgen in der zweiten Version.
6. **Verkauf:** Bronze und Silber für alles, dann der Gold-Layer Verkauf mit der Liste besonderer Bücher. Beides läuft ganz über Databricks, ohne Synology.
7. **Bibliothek:** Synology-Plugin mit Abgleich, Import und Export für BOOKcook, Gold-Layer Bibliothek mit Cover und Klappentext, danach die Bibliotheks-App: zuerst Katalog, Buchseite, Standort und einfacher Buch-Scan, dann Leseliste und Inventur.

**Zeitannahmen:** Den Code schreibt Claude Code. Ein Baustein in erster Version, etwa die Pipeline bis Silber oder die Erfassungs-App mit Regalfoto, ist eine Sache von Tagen, nicht Monaten. Die Dauer bestimmen die Schritte, die ein Mensch machen muss: Zugänge einrichten, fotografieren, den Pilot von Hand prüfen, App und Plugin am echten Gerät ausprobieren, Funktionen abnehmen. Code liest du nicht; den prüft Claude mit Tests. Die Pipeline braucht die App nicht; mit Kamera und QR-Etiketten im Bild lässt sich jederzeit weiterarbeiten.

**Zugriffstest im Einzelnen**

| Frage | Betrifft |
| --- | --- |
| Erreicht Databricks Mistral, jeden Katalog und jeden Buchdienst? | Pipeline |
| Läuft eine Databricks App in der Free Edition, und erreicht sie Mistral? | schneller Weg |
| Klappt die Anmeldung an der Databricks App von einem Android-Handy, auch für Uploads im Hintergrund? | Erfassungs-App |
| Nimmt die Databricks App Fotos in voller Größe an, oder muss die App direkt in den Bildspeicher laden? | Erfassungs-App |
| Steht der Databricks App eine PostgreSQL-Datenbank zur Verfügung? Sonst führt sie ihre Betriebsdaten in Tabellen. | Server |
| Lassen sich SQL- und Dateischnittstelle von außen mit einem Zugang nutzen, der nur ein Schema sieht? | Synology-Plugin, „ein Zugang, eine Sammlung“ |
| Lässt sich auf dem NAS ein leeres Testpaket installieren? | Synology-Plugin |

## Offene Fragen

1. Erreicht die kostenlose Databricks-Version Mistral und die Buchkataloge?
2. Welche Kataloge eignen sich für Russisch und Spanisch?
3. Wie sieht eine echte Exportdatei aus BOOKcook aus: Feldnamen, Zeichensatz, Cover? Du erzeugst sie privat; ins Repository kommen nur Feldnamen und eine künstliche Beispieldatei.
4. Was sagen die Bedingungen von Mistral zu Speicherung und Training mit hochgeladenen Bildern?

## Beantwortet

| Frage | Antwort |
| --- | --- |
| Bleibt eine aufgelöste Sammlung digital erhalten? | Nein, sie wird am Ende als Ganzes gelöscht. |
| Was macht ein Buch besonders? | Allgemeine Bedeutung, nicht persönlicher Wert. |
| Welche Bücher werden vor dem Verkauf aufgeschlagen? | Keine. |
| Welcher Fehler wiegt schwerer? | Zeit zählt mehr als ein übersehenes besonderes Buch. |
| Welche Lizenz gilt? | MIT. |
