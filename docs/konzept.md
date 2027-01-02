# Konzept

**Kurzfassung:** Zwei Android-Apps: Die Erfassungs-App nimmt Kästen, Regalböden und einzelne Bücher auf und führt den Verkauf. Die Bibliotheks-App ist für den Alltag und hat nur einen einfachen Buch-Scan. Mistral liest, Databricks bestimmt und reichert an. Der Verkauf läuft direkt über Databricks. Für die Bibliothek holt sich ein Synology-Plugin die Daten in Intervallen und hält sie lokal. Gebaut wird in zwei Phasen: Erfassung und Verkauf laufen zuerst lokal, beginnend mit einem Pilot mit zehn Regalböden, und kommen nach dem Funktionstest in die Cloud. Danach folgt die Bibliothek. Größtes offenes Risiko ist, ob die kostenlose Databricks-Version Mistral und die Buchkataloge erreicht.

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
- **Lesen:** Jeder freigestellte Rücken wird einzeln gelesen. Was unlesbar ist, bleibt leer; das Modell darf nichts ergänzen. Bestätigt danach nichts den Titel, kein Katalog, kein Scan, kein zweites Foto und kein Mensch, wird der Rücken ein zweites Mal gelesen: Kommt etwas anderes heraus, steht das Buch mit beiden Lesungen zur Prüfung an.
- **Bestimmen:** Je nach Sprache liefert ein passender Katalog mögliche Ausgaben, für deutsche Bücher die Deutsche Nationalbibliothek (DNB). Mistral wählt nur aus dieser Liste und begründet die Wahl. Hat ein Buch keine ISBN, sucht die Pipeline zuerst mit dem Erscheinungsjahr von seinen Seiten, ohne Jahr mit dem Verlag, auch dem vom Rücken; findet das nichts, ohne beides, denn beides kann falsch gelesen sein. Steht der gelesene Verlag bei keinem Treffer dieses Jahres, wohl aber ohne Jahr, wird gefragt. Mehrere Katalogsätze mit derselben ISBN, etwa Auflagen eines Taschenbuchs, stehen nur einmal zur Wahl; worin sie sich widersprechen, Jahr oder Auflage, bleibt leer. Unter mehreren Treffern entscheidet der Verlag, auch bei anderer Schreibweise, danach Auflage und Jahr, soweit gelesen: Wählt Mistral dagegen, nennt es keinen Treffer oder bleiben mehrere Ausgaben, die nichts am Buch Gelesene unterscheidet, etwa zwei Auflagen desselben Verlags ohne gelesenes Jahr, bleibt die Ausgabe offen, und ein Mensch wird gefragt; sind die möglichen Ausgaben alle dasselbe Werk, gilt schon, worin sie übereinstimmen ([Werk und Ausgabe](../contracts/README.md#werk-und-ausgabe)). Findet die Suche mit dem ganzen gelesenen Titel und Autor nichts, sucht die Pipeline lockerer: ohne Bandangabe, Untertitel und Zusätze wie „(Hg.)“, danach ohne Autor. Besteht der gelesene deutsche Titel aus zwei Wörtern und nennt ihn kein Treffer, sucht sie die beiden auch zusammengeschrieben, selbst wenn beide lockereren Suchen schon liefen: Am Rücken steht ein zusammengesetztes Wort oft auf zwei Zeilen. Als Ausgabe gilt, was so gefunden wird, nur nach der Wahl durch Mistral. Bleibt die Ausgabe offen, zeigt die App je Vorschlag Jahr, Verlag und ISBN und dazu nur, worin sich die Vorschläge unterscheiden, etwa Einband, Seitenzahl, Höhe oder Auflage laut Katalog. Hat der Katalog mehr Treffer, als abgerufen oder gezeigt wurden, sagt sie, dass die eigene Ausgabe fehlen kann.

## Zwei Handy-Apps

|  | Erfassungs-App | Bibliotheks-App |
| --- | --- | --- |
| Aufgabe | viele Bücher schnell aufnehmen, prüfen, verkaufen, Inventur | suchen, nachschlagen, am Regal stöbern, einzelne Bücher ergänzen |
| Aufnahme | ganzer Kasten, Regalfoto, Buch-Automatik | einfacher Buch-Scan |
| Backend | Databricks | Synology, ersatzweise Databricks |
| Nutzer | du | auch andere im Haushalt |
| Anspruch | Werkzeug, darf technisch sein | einfach und auf Dauer stabil |

Beide teilen sich Kamera, Barcode, API-Zugriff und Gestaltung als gemeinsame Module. Der folgende Teil beschreibt die Erfassungs-App; die Bibliotheks-App steht unter „Zwei Endanwendungen“.

Erfassen und Prüfen laufen unabhängig voneinander. Die Kamera wartet nie auf Netz, Upload oder Pipeline. „Backend“ meint die Gegenstelle der App: das Synology-Plugin oder eine Databricks App. In Phase 1 läuft das Programm der Databricks App am eigenen Rechner, siehe „Umsetzung“.

| Modus | Gedacht für | Verarbeitung | Rückmeldung |
| --- | --- | --- | --- |
| Ganzer Kasten | erste Erfassung ganzer Räume | Databricks, alle Bilder eines Kastens in einem Lauf | je Kasten |
| Regalfoto | Nachfotos, kleine Regale | Pipeline, Foto für Foto | je Boden |
| Einzelnes Buch | unsichere, wertvolle und neue Bücher | Seiten und Barcode am Handy, Text in der Pipeline | je Buch |

### Standorte und Regalplan

Ein Standort hat fünf Stufen: **Wohnung → Zimmer → Regal → Kasten → Fach**. Ein Regal ist eine Einheit aus einem oder mehreren Kästen neben- und übereinander. Ein Aufsatz gehört zu seinem Kasten, ein daraufgestellter Kasten ist ein eigener. Bücher oben auf einem Kasten stehen „obenauf“. Was wo steht, hält der Regalplan fest; beim Buch steht nur die Kennung von Kasten und Fach; das Fach ist der `boden` im Standort ([Entscheidung 0018](entscheidungen/0018-regalplan-neben-dem-standort.md)).

1. **Fotografieren:** das ganze Regal. Lesbar müssen die Buchrücken dafür nicht sein.
2. **Vorschlag:** Die KI erkennt Kästen und Fächer. Der Plan liegt mit Kennungen (Kasten A, Fach 3) über dem Foto.
3. **Berichtigen:** Kasten oder Fach ergänzen, teilen, verschieben, entfernen. Im Versuch fehlten jedes Mal einige Fächer. Ohne deine Bestätigung gilt kein Plan.
4. **Anstückeln:** Passt das Regal nicht auf ein Foto, überlappen sich mehrere um etwa einen halben Kasten. Gleiche Bücher und Bretter geben den Anschluss vor; ist er nicht eindeutig, wird gefragt. Annahme, geprüft wird sie an echten Fotos.

Ohne Foto lässt sich ein Regal von Hand anlegen: Wohnung, Zimmer, Name, Zahl der Kästen und Fächer; Bekanntes wird vorgeschlagen, Neues eingetippt. Zusammengesetzt wird nur der Plan, gelesen werden die Bücher weiter aus Einzelbildern.

### Erfassen: Regalfoto

1. **Standort setzen:** QR-Etikett am Regalboden scannen, zum Beispiel `sammlung-a/K03/B2`. Alle folgenden Fotos gehören zu diesem Boden.
2. **Fotografieren:** Das Foto wird sofort am Handy gespeichert, die Kamera ist gleich wieder bereit. Schärfe und Helligkeit prüft das Handy selbst, als Hinweis ohne Sperre.
3. **Hochladen:** läuft im Hintergrund aus einer Warteschlange und setzt nach Netzausfall oder Neustart fort. Mit Netz vor Ort kommen Rückmeldungen schon während der Erfassung.

### Erfassen: ganzer Kasten (Bulk-Modus)

Du fährst den Kasten Boden für Boden ab, wie bei einem Panorama. Verarbeitet wird erst, wenn der ganze Kasten erfasst und hochgeladen ist.

Stand der ersten Version: Ausgelöst wird von Hand, und vor dem ersten Foto eines tieferen Bodens tippst du „Nächster Boden“ (von oben nach unten, auf jedem Foto nur ein Boden). Selbstauslösen und Führung am Handy (Punkte 2 und 3) folgen später.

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
- **Impressum als vierte Aufnahme:** Auflage und Jahr stehen meist nur innen. Bei Büchern ohne ISBN bittet die App darum. Auch Widmungen lassen sich so festhalten.
- **Zuordnung:** Ein Scan aus dem Posteingang gehört zum bereits erfassten Buch. Sonst sucht die App zuerst am selben Platz, dann in der ganzen Wohnung nach einem Treffer und fragt bei Zweifeln nach, statt ein zweites Exemplar anzulegen ([Umgestellt oder doppelt](#umgestellt-oder-doppelt)).

### Scannen am Rechner: Serien-Scan

Bei vielen Ausgaben lässt sich am Buchrücken nicht sicher bestimmen, welche es ist, und in die ISBN-Liste kommen nur gescannte Bücher. Für einen ganzen Kasten hält man ein Buch nach dem anderen vor eine Webcam am Rechner und tippt dazwischen nichts an ([`serienscan/`](../serienscan/README.md)). Mit dem [Scan-Karton](../gestell/README.md) bleibt dabei der Abstand gleich. Das Handy kann später dazukommen.

- **Standort:** Fach im Regalplan antippen, alle folgenden Bücher gehören dorthin, bis ein anderes dran ist. Das geht auch ohne Fotos: In einem Kasten ohne fotografiertes Buch legt jede ISBN, die sonst nirgends in der Sammlung steht, ein neues Buch an; Regalfotos können später dazukommen.
- **Lesen:** Strichcode oder gedruckte ISBN, am eigenen Rechner. Eine gedruckte Nummer zählt erst nach zwei gleichen Lesungen. Gespeichert werden die Nummer und eine Zeitmessung samt gelesenen Ziffern, kein Bild.
- **Mehrere ISBN:** Steht direkt bei einer, dass sie zu einer anderen Ausgabe gehört (Original, E-Book, Gesamtwerk), zählt die übrige; „Originalausgabe“ oder „Gesamtausgabe“ genügt dafür nicht. Bleiben mehrere, erscheint sofort eine kurze Auswahl mit Titel, Verlag und Jahr je ISBN, eine Taste genügt. Das Scannen hält dafür nicht an, und ohne Wahl gilt keine Nummer als gescannt. Im Zweifel gibt es eine Frage zu viel: Eine Frage verschwindet nur durch Wahl oder Verwerfen; zeigt ein Buch mehrere Nummern, zählt keine gedruckte von selbst, ein einzelner Strichcode schon; eine danach gezählte steht bei der Frage als „schon gescannt“. Das nächste Buch erkennt das Programm nach einer Bewegung an anderen Farben, am leeren Karton oder daran, dass keine der gesehenen Nummern mehr dasteht; zwei gleich aussehende, direkt getauschte Bücher mit einer gemeinsamen Nummer hält es für eines.
- **Messen:** Bei jedem Buch läuft mit, wie lange es vom Auflegen bis zum Erkennen dauert und woran es liegt, wenn es hakt. So lässt sich das Lesen gezielt verbessern.
- **Zuordnen:** zum schon erfassten Buch im Kasten, über die geltende ISBN, die möglichen Ausgaben, sonst über Titel und Autor laut Katalog. Von selbst nur, wenn genau ein Buch ohne Scan passt; ein Ton bestätigt, ein anderer meldet eine offene Frage. Passt im Kasten keines, zählt die ganze Wohnung: Das Buch gilt dann als umgestellt ([Umgestellt oder doppelt](#umgestellt-oder-doppelt)).
- **Hefte ohne ISBN:** Eine ISSN oder eine Reclam-Bestellnummer gibt den Ton „keine ISBN, weglegen“ und kommt in eine private Liste; als gescannt gilt nichts. Zur ISSN nennt die Zeitschriftendatenbank die Reihe. Zur Reclam-Nummer gibt es einen Vorschlag, wenn ein Katalog die errechnete ISBN als Heft dieser Nummer kennt; ein Mensch ordnet ihn einem erfassten Buch zu und bestätigt damit Titel, Autor, Reihe und Nummer.
- **Am Schluss:** zuerst die offenen Fragen, also die unklaren Scans mit Rückenbild zum Antippen und die offene Auswahl zwischen ISBN, dann die Hefte ohne ISBN und die Bücher ohne Scan mit Platz im Regal. Wie viele Fragen offen sind, steht schon während des Scannens auf der Seite. Bücher ohne lesbare ISBN lassen sich dort durch Wahl der Ausgabe klären; als gescannt gelten sie damit nicht.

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
- **Sichere Treffer:** gelten ohne Bestätigung. Ein ganzer Boden lässt sich mit einem Tipp freigeben; eine Ausgabe, die nur gewählt und durch nichts belegt ist, gilt als wahrscheinlich und wird dabei nicht bestätigt.
- **Nichts geht verloren:** Unbeantwortete Fragen bleiben offen und halten die übrigen Bücher nicht auf.
- **Korrekturen haben Vorrang:** Ein später eintreffendes KI-Ergebnis überschreibt keine bestätigte Angabe.
- **Falsche Ausgabe:** Wer Titel oder Autor berichtigt, ohne eine Ausgabe zu bestätigen, verwirft damit die gewählte: Was nur aus ihr kam, etwa ISBN, Verlag und Jahr, fällt weg, außer die gescannte ISBN gehört zu ihr.

### Umgestellt oder doppelt

Taucht ein Buch in derselben Wohnung an einem anderen Platz auf, als im Bestand steht, gilt es als **umgestellt**, nicht als zweites Exemplar. Das gilt für Fotos und Scans, in jeder Sammlung ([Entscheidung 0020](entscheidungen/0020-umgestellt-statt-doppelt.md)).

1. **Wiederfinden:** Gesucht wird in der ganzen Wohnung: gleiche ISBN, sonst gleicher Titel, Autor und Band.
2. **Rücken vergleichen:** Das neue Rückenfoto wird neben das gespeicherte gelegt: Farben, Schrift, Verhältnis von Höhe und Breite, Gebrauchsspuren.
3. **Entscheiden:**

| Lage | Ergebnis |
| --- | --- |
| Rücken passen zusammen | umgestellt: neuer Standort, der alte bleibt im Verlauf |
| Vergleich unklar, oder ein Rückenfoto fehlt, etwa beim Scan | umgestellt, mit Hinweis im Posteingang und beiden Bildern, soweit vorhanden |
| Rücken sind deutlich verschieden, etwa eine andere Ausgabe | eigenes Buch |
| beide zugleich gesehen: im selben Durchgang an zwei Plätzen fotografiert | zwei Exemplare |
| der alte Platz zeigt das Buch danach noch, und kein Foto seit der letzten Sichtung dort zeigt ihn ohne | zwei Exemplare |
| der alte Platz war seither ohne das Buch fotografiert und zeigt es wieder | zurückgestellt, also wieder umgestellt |
| mehrere Bücher im Bestand passen gleich gut | Frage im Posteingang; bis zur Antwort ist das neu gesehene offen |
| der ganze Kasten neu fotografiert, das Buch steht in einem anderen Fach | neues Fach, ohne Hinweis und ohne Vergleich |

- **Dasselbe Buch bleibt dasselbe:** Scan, bestätigte Ausgabe, Korrekturen, Vormerkung und Status gehen mit. Ein vorgemerktes Buch bleibt also gesperrt.
- **Rückgängig:** „Doch zwei Bücher“, im Posteingang oder beim Buch selbst, legt das zweite Exemplar an. Das alte behält alle Eingaben und steht wieder am alten Platz. Danach entscheidet das Programm für dieses Paar nicht mehr selbst.
- **Ein Scan beweist kein zweites Buch:** Du hast es dabei in der Hand, es kann eben aus dem fotografierten Kasten kommen. Zugleich gesehen heißt daher immer: auf Fotos desselben Durchgangs, mit höchstens 30 Minuten Pause dazwischen (Annahme, Wert in `config/`).
- **Ausdrücklich neu:** Wählst du beim Scannen „Neues Buch“, entsteht ein eigenes, ohne Suche.
- **Noch ohne Fach:** Ein Buch, das ohne Fach erfasst wurde, bekommt so beim ersten Foto oder Scan am Regal seinen Platz.
- **Nicht in Frage kommen** abgegebene Bücher und solche, für die eine andere ISBN gescannt oder von dir genannt ist.
- **Grenzen:** Zwischen zwei Wohnungen gilt die Regel nicht, dort können beide eines haben. Steht ein Kasten in keinem Regalplan, zählt er nur dann zur selben Wohnung, wenn der Plan der Sammlung höchstens eine nennt; sonst wird gefragt. Mehrere gleiche Rücken auf einem Foto sind immer mehrere Bücher.

**Dasselbe Fach noch einmal:** Ein Fach lässt sich jederzeit neu fotografieren, ohne dass etwas doppelt wird. Auch ein unlesbarer Rücken bleibt dabei dasselbe Buch: Er steht zwischen denselben Nachbarn wie vorher. Was du selbst eingetragen hast, bleibt dabei immer bei seinem Eintrag. Eine Grenze bleibt: Ragt auf dem Foto eines einzelnen Fachs ein Buch aus dem Nachbarfach herein, kann es dorthin umgestellt werden, bis sein eigenes Fach wieder fotografiert ist. Ein Fach gehört immer in eine einzige Aufnahme, auch wenn sie aus mehreren Fotos besteht: Kommen seine zwei Hälften als getrennte Aufnahmen, können unlesbare Bücher der zweiten für die der ersten gehalten werden und im Bestand fehlen.

Gemessen an 109 Paaren aus den Pilotfotos, nach Augenschein festgelegt, an einem Lauf: Von 64 Paaren verschiedener Bücher hielt das Modell keines für gleich, von 45 gleichen nur eines für verschieden, einen schlechten Ausschnitt. Im Betrieb wird aber nur bei gleichem Titel verglichen, und davon gab es mit verschiedenen Büchern nur fünf Paare. Das bleibt daher eine Annahme, bis mehr Fotos da sind. Ein Vergleich kostet rund 0,3 US-Cent.

### Technik dahinter

**Ablauf für einen ganzen Kasten**

1. Die App lädt alle Bilder hoch und zuletzt eine Abschlussdatei mit Reihenfolge und Anzahl. Erst sie startet den Job, ein halber Kasten wird also nie verarbeitet.
2. Databricks verarbeitet die Bilder: Buchrücken finden, freistellen, lesen. Einige Modellaufrufe laufen gleichzeitig (`config/ki.toml`), ausgewertet wird in fester Reihenfolge; Silber rechnet der Treiber. Wie viele Aufrufe sinnvoll sind, begrenzt vor allem das Anfragelimit von Mistral, nicht die Rechenleistung.
3. Danach führt ein gemeinsamer Schritt die Bilder zusammen. Durch die Überlappung ist jeder Buchrücken zwei- bis dreimal gelesen; stimmen die Lesungen überein, steigt die Sicherheit.
4. Doppelte Funde werden nach ihrer Position im Regal zusammengeführt, nicht nach dem Titel. Sonst verschwinden echte Doppelexemplare und mehrbändige Werke. Ein am Bildrand abgeschnittenes Buch geht innerhalb einer Aufnahme in dem auf, das ein anderes Foto an dieser Stelle ganz zeigt; weil schräg aufgenommene Fotos am Rand schlecht aufeinanderliegen, zählt dafür auch, neben welchem Rücken es im eigenen Foto steht. Ob ein Buch schon an einem anderen Platz im Bestand steht, wird erst danach geprüft ([Umgestellt oder doppelt](#umgestellt-oder-doppelt)).

**Einzelaufnahmen, Rückstau und Fehler**

- **Ein Weg für alles:** Auch Regalfotos und einzelne Bücher laufen über die Pipeline. Der Server stößt sie nach dem Abschluss selbst an, denn neue Dateien erkennt Databricks laut [Dokumentation](https://docs.databricks.com/jobs/file-arrival-triggers) nur etwa im Minutentakt. Ein schneller Weg an der Pipeline vorbei ist zurückgestellt ([Entscheidung 0015](entscheidungen/0015-uebergabe-ueber-dateien.md)).
- **Rückstau:** Fotografierst du schneller, als verarbeitet wird, wächst nur die Warteschlange. Jedes Foto hat eine feste Kennung, daher erzeugt ein wiederholter Upload keine Dubletten.
- **Fehler:** Fehlgeschlagene Schritte wiederholen sich automatisch. Erst nach mehreren Versuchen erscheint das Foto im Posteingang.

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
- **Russisch:** In der [Sprachliste](https://developers.google.com/ml-kit/vision/text-recognition/v2/languages) der Google-Texterkennung fehlt Russisch. Kyrillische Titel liest daher Mistral.
- **Austauschbar:** Das eigene Modell liegt hinter einer Schnittstelle. Öffnet Google die TPU für den G4 oder kommt ein neueres Pixel, ändert sich nur der Rechenweg.

## Daten in drei Schichten

Bronze hält fest, was gesehen wurde. Silber sagt, welches Buch es ist. Gold bereitet es für den Zweck auf, und zwar je Sammlung anders: beim Auflösen als Verkaufsanalyse, sonst als Bibliothek.

Bronze und Silber sind für beide Sammlungen gleich aufgebaut, Gold nicht. Jede Sammlung hat ihre eigenen Tabellen, in einem eigenen Schema mit eigenem Bildspeicher. Es gibt keine gemeinsame Tabelle mit einer Spalte „Sammlung“. So kann keine vergessene Bedingung die Daten vermischen, und eine Sammlung lässt sich als Ganzes sichern oder löschen.

| Schicht | Tabelle | Inhalt |
| --- | --- | --- |
| Bronze | `fotos` | Originalfoto, Standort, Aufnahmezeit, Prüfsumme gegen Dubletten |
| Bronze | `buchruecken` | Fund: Position im Foto und freigestelltes Bild |
| Bronze | `ki_antworten` | jeder KI-Aufruf mit Rohantwort, Modell- und Prompt-Version |
| Bronze | `ereignisse` | Änderungen aus der App, wie empfangen |
| Silber | `ausgaben` | Autoren, Übersetzer, Illustratoren, Titel, Originaltitel und Originalsprache, Reihe mit Bandnummer, Verlag, Auflage, Erscheinungs- und Druckjahr, ISBN, Sprache, Originalschreibweise, Umschrift, Katalognummer |
| Silber | `werke` | worin die möglichen Ausgaben eines Exemplars übereinstimmen, solange das Werk feststeht und keine Ausgabe bestimmt ist |
| Silber | `exemplare` | ein Eintrag je physischem Buch: Ausgabe, Sicherheit, Zustand, Status, Maße, signiert, Widmung |
| Silber | `standorte` | Raum, Kasten, Boden, Reihe, Position, gültig von/bis |
| Silber | `sichtungen` | wo ein Buch gesehen wurde und wie entschieden: derselbe Platz, umgestellt, eigenes Buch oder Frage |
| Silber | `korrekturen` | bestätigte Angaben aus der App, haben immer Vorrang |
| Silber | `vorschlaege` | mögliche Ausgaben je Exemplar aus den Katalogen |
| Gold Bibliothek | `buecher` | Cover, Klappentext, Autoreninfo, Themen, je Angabe mit Quelle |
| Gold Verkauf | `verkauf` | Verkaufsweg mit Begründung, Sperre, Paket, angenommen ja/nein |
| Gold Verkauf | `isbn_listen`, `pakete`, `kennzahlen` | Listen in Blöcken zu 100, Paketzuordnung, Stand der Kennzahlen |
| Gold Verkauf | `besondere` | Art des Werts, Grund, deine Entscheidung |
| Gold Bibliothek | `bibliothek` | Suchindex und Regalansicht aller Bücher |
| Technik | `auftraege` | Stand je Foto: Schritt, Versuche, Fehler |
| Technik | `rueckmeldungen`, `aenderungen` | nummerierte Einträge für Posteingang und Abgleich |
| Technik | `verarbeitet` | Ereignisse und Nachfotos, die in den Gold-Tabellen schon wirken |
| Bronze | `aufnahmen` | Kasten, Regalfoto oder Buch, Bilder in Reihenfolge; erst, wenn vollständig |
| Bronze | `buchseiten` | Vorderseite, Rücken, Rückseite, Impressum: Bild und Barcode |
| Bronze | `katalogantworten` | Anfrage, Quelle, Zeitpunkt und Rohantwort; Grundlage für eine Neuberechnung ohne neue Abfragen |
| Bronze | `importe` | Buchdaten aus BOOKcook, Zeile für Zeile, mit Datei und Profilversion; nur Bibliothek |
| Silber | `statusverlauf` | jeder Statuswechsel mit Zeitpunkt, Grundlage der Reports |
| Bronze | `ki_eingaben`, `ki_prompts`, `ki_aufrufe` | was die KI genau bekam, mit welchem Prompt, und was sie dabei überlegte |
| Silber | `spuren` | welcher Beleg je zu welchem Buch gehörte; wird nur ergänzt |
| Technik | `laeufe` | jeder Lauf mit Änderungen: Programmstand, Einstellungen, letzte Nummern |
| Silber | `nutzung` | Lesestatus, Bewertung, Notizen und Schlagwörter; nur auf dem Synology, nicht in Databricks |
| Gold Bibliothek | `bilder` | Thumbnails von Cover und Buchrücken in zwei Größen |

- **Originalfoto behalten:** Nur mit dem Original lässt sich ein Buchrücken später besser freistellen.
- **Ausgabe und Exemplar trennen:** Zwei gleiche Bücher teilen sich Cover und Klappentext, haben aber eigene Standorte.
- **Standort mit Verlauf:** Wird ein Buch umgestellt, bleibt der alte Standort nachvollziehbar.

## Digitaler Zwilling

Jedes physische Buch hat einen digitalen Zwilling: seine ganze Geschichte vom ersten Foto des Rückens bis heute, mit allen Bildern. Nichts davon wird überschrieben, auch kein Irrtum. Er beantwortet zwei Fragen: „Was ist mit diesem Buch passiert?“ und „Woraus kann die Erkennung lernen?“ Begründung: [Entscheidung 0023](entscheidungen/0023-digitaler-zwilling-aus-belegen.md).

| Teil | Inhalt | Woher |
| --- | --- | --- |
| Bilder | jedes Regalfoto mit dem Rahmen um das Buch, jeder Ausschnitt, jede Buchseite | `fotos`, `buchruecken`, `buchseiten` |
| Versuche | jeder KI-Aufruf, auch gescheiterte und spätere mit neuem Prompt: Bild oder Text der Frage, Überlegung, Antwort, Modell, Kosten | `ki_antworten`, `ki_eingaben`, `ki_aufrufe`, `ki_prompts` |
| Kataloge | jede Abfrage zu diesem Buch samt Antwort, auch ohne Treffer | `katalogantworten`, `spuren` |
| Eingaben | Scan, Korrektur, Bestätigung, Vormerkung, Status, Ankauf und Paket, mit dem Wert davor | `ereignisse`, `rueckmeldungen` |
| Orte | jeder Standort mit Zeitraum, jedes Umstellen mit beiden Rückenbildern | `standorte`, `sichtungen` |
| Fassungen | was das System wann für dieses Buch hielt und mit welchem Programmstand | `rueckmeldungen`, `laeufe` |
| Frühere Zuordnung | Belege, die einmal zu diesem Buch zählten und jetzt zu einem anderen | `spuren` |

- **Zusammengestellt, nicht doppelt gespeichert:** Der Zwilling entsteht aus den Tabellen. Eine bessere Darstellung gilt damit sofort auch für alte Bücher.
- **Kennzahlen je Buch:** Zahl der Sichtungen, Versuche, Korrekturen und Umzüge sowie die KI-Kosten.
- **Ansehen:** Ein Befehl am Rechner schreibt je Buch eine Seite und dazu eine Übersicht mit Suche (`zwilling/`). Derselbe Verlauf liegt als JSON daneben.
- **Bleibt mit der Sammlung:** Der Zwilling gehört zu genau einer Sammlung, wird mit ihr gesichert und mit ihr gelöscht. Ein abgegebenes Buch behält seinen.
- **Privat:** Fotos und Standorte zeigen Räume und Besitz. Nichts davon verlässt den Rechner von selbst.

### Lernen aus den Zwillingen

Ein zweiter Befehl macht aus den Zwillingen Beispiele mit Frage und richtiger Antwort, je Aufgabe der KI eine Datei mit den Bildern dazu. Trainiert wird dabei nichts.

| Aufgabe | Beispiel | Richtig ist |
| --- | --- | --- |
| Rücken lesen | Ausschnitt | Titel und Autor laut Bestätigung, Scan oder eindeutigem Katalogtreffer |
| Seite lesen | Foto einer Buchseite | ebenso |
| Ausgabe wählen | Gelesenes und Liste der Treffer | der Platz der bestätigten Ausgabe |
| Rücken finden | Regalfoto | die Rahmen; je Rahmen steht dabei, ob das Buch bestätigt ist |

- **Herkunft zählt:** Jedes Beispiel nennt, worauf die richtige Antwort beruht: `mensch`, `scan` oder `katalog`. Was nur die KI behauptet, wird nie zur Wahrheit.
- **Fehler sind wertvoll:** Zu jedem Beispiel stehen die falschen Antworten dabei, auch die aus früheren Versuchen. Daraus lassen sich Vergleichspaare bilden und schwache Stellen je Sprache ablesen.
- **Lernen und Prüfen getrennt:** Ein fester Teil ist nur zum Prüfen da. Geteilt wird nach Werk, damit dasselbe Buch nie auf beiden Seiten steht. Die zurückgehaltenen Böden des Pilots gehören immer zum Prüfteil.
- **Was am Rücken steht, geht vor:** Nennt der Katalog einen längeren Titel, gilt die Lesung als richtig, wenn sie denselben Titel meint. Sonst lernte das Modell, mehr zu „lesen“, als dasteht.
- **Rechte:** Nach den [Bedingungen von Mistral](https://legal.mistral.ai/terms/commercial-terms-of-service) (Stand 25.9.2026) gehören die Antworten dem Kunden; untersagt ist, damit die Produkte von Mistral nachzubauen. Die Zusatzbedingungen sind nicht geprüft. Vor einem Training mit den Überlegungen des Modells noch einmal nachlesen. Das ist eine Einschätzung, keine Rechtsberatung.

### Was später dazukommen kann

- **Lebenslauf in der App:** beim Buch antippen, was mit ihm passiert ist. Braucht einen neuen Aufruf der API.
- **Bilder aus dem Serien-Scan:** das beste Bild mit Strichcode und jeder Fehlversuch, als Lernstoff für das Lesen der ISBN. Setzt voraus, dass der Serien-Scan Bilder aufhebt.
- **Zustand über die Zeit:** Rückenbilder desselben Buchs aus verschiedenen Jahren nebeneinander, etwa für Verblassen und Schäden.
- **Erinnerungen:** Widmung, Herkunft und Notizen mit Foto, als eigene Eingabe.
- **Nachbarn:** neben welchen Büchern es stand, aus den Positionen am Boden.

## Sprachen

Der Bestand enthält vor allem Deutsch, Englisch, Französisch und Russisch. Italienisch, Spanisch und weitere Sprachen kommen nur vereinzelt vor. Lesen ist dabei das kleinere Problem: Mistral führt alle sechs genannten als [unterstützte Sprachen](https://docs.mistral.ai/resources/languages). Schwieriger ist die genaue Ausgabe, denn die DNB deckt vor allem deutschsprachige Bücher ab.

| Sprache | Erste Quelle | ISBN beginnt mit |
| --- | --- | --- |
| Deutsch | [DNB](https://www.dnb.de/EN/sru), dann [K10plus](https://wiki.k10plus.de/display/K10PLUS/SRU) | 978-3 |
| Englisch | [Open Library](https://openlibrary.org/dev/docs/api/covers) | 978-0, 978-1 |
| Französisch | [Nationalbibliothek BnF](https://www.bnf.fr/fr/service-sru-catalogue-general-de-la-bnf) | 978-2 |
| Italienisch | [Verbundkatalog SBN](https://alphabetica.it/en-US/web/opacsbn/accesso-z39.50-a-opac-sbn) | 978-88 |
| Spanisch | noch offen | 978-84 für Spanien |
| Russisch | [FantLab](https://api.fantlab.ru/search-editions?q=9785170800858); Rest von Hand über Ozon | 978-5 |

- **Reihenfolge:** Die KI erkennt die Sprache am Buchrücken, danach fragt die Pipeline den passenden Katalog ab. Bei keinem Treffer folgen Open Library und Google Books.
- **Stand:** Gebaut sind DNB, K10plus (Verbundkatalog von GBV und SWB, Daten unter [CC0](https://wiki.k10plus.de/display/K10PLUS/Open+Data)), BnF, FantLab und Open Library; SBN und Google Books folgen später. In einer ersten Messung fand FantLab 26 von 30 russischen Titeln, Open Library 8: Dort stehen viele nur in einer Umschrift, und die ist nicht eindeutig. Gesucht wird deshalb kyrillisch.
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
| Am Ende | als Ganzes sichern oder löschen | bleibt |

- **Kein Vergleich über Sammlungen hinweg:** Suche, Dubletten, Inventur und Kennzahlen gelten immer für genau eine Sammlung.
- **Direkt in die Verkaufsanalyse:** Jedes beim Auflösen erfasste Buch bekommt ohne Vorauswahl einen Verkaufsweg. Nimmst du eines heraus, setzt du es auf „entnommen“, dann fällt es aus der Analyse.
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
* **Inventur:** Einen Kasten mit der Erfassungs-App erneut abfahren. Die Pipeline vergleicht mit dem Bestand und meldet fehlende, neue und umgestellte Bücher; ein umgestelltes zählt weder als fehlend noch als neu.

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
| Älter als etwa 1970, Kunstband | Antiquariat ansehen lassen |
| Altes Lexikon, Buchclub-Ausgabe, sichtbar beschädigt | spenden oder Altpapier |
| Fremdsprachig mit ISBN | wie deutsche Bücher scannen; momox und Bookbot nehmen auch andere Sprachen |
| Fremdsprachig ohne ISBN, etwa ältere sowjetische Ausgaben | Antiquariat mit passendem Schwerpunkt, sonst spenden |

Es gilt die erste passende Regel. Annahmen bis zum Pilot:

- Ein Lexikon gilt als alt, wenn es vor 1970 erschienen ist.
- Was angesehen werden soll, geht vor: Ein beschädigter Kunstband oder ein beschädigtes altes Buch kommt zuerst zum Antiquariat. Ein beschädigtes neueres Buch ohne ISBN wird gespendet.
- Solange du keinen Status gesetzt hast, folgt er dem Weg. In eine ISBN-Liste kommen nur Bücher mit Status „verkaufen“, für die noch kein Ankäufer geantwortet hat. In Liste und Paket kommt ein Buch erst, wenn es eingeordnet ist: Titel bekannt, Kataloge gefragt, Gattung und Merkmale geliefert.
- Abgegeben bleibt abgegeben: Ein später geänderter Weg oder eine neue Vormerkung nimmt nichts davon zurück. Nur du selbst kannst es zurücknehmen, und nur auf „offen“.

### Besondere Bücher

Manche Bücher sind mehr als ihr Ankaufspreis. Welche das sind, entscheidest allein du: Kolophon stuft kein Buch von selbst als besonders ein, weder nach Regeln noch durch die KI, die Kataloge oder eine eigene Liste.

1. **Vormerken:** Fällt dir beim Fotografieren oder Durchsehen etwas auf, genügt ein Tipp. Dazu kannst du die Art des Werts nennen (persönlich, bibliophil, historisch, regional oder thematisch, selten, Zusammenhang, Geld) oder sie offen lassen.
2. **Zurückhalten:** Ein vorgemerktes Buch kommt in keine ISBN-Liste und kein Paket, bis du entschieden hast.
3. **Entscheiden:** Die App zeigt die vorgemerkten Bücher nach Kasten und Boden sortiert: behalten, in der Familie weitergeben, Antiquariat, Archiv oder Bibliothek anbieten, doch verkaufen.

| Entscheidung | Status | Verkauf |
| --- | --- | --- |
| noch keine | zurückgehalten | gesperrt |
| behalten, in der Familie weitergeben, Archiv oder Bibliothek anbieten | entnommen | gesperrt |
| Antiquariat | Antiquariat | gesperrt |
| doch verkaufen | aus dem Verkaufsweg | frei |

- **Doch verkaufen** gilt nur für die Arten der Gründe, die du dabei gesehen hast. Kommt später eine andere Art dazu oder merkst du das Buch noch einmal vor, ist es wieder gesperrt.
- **Nur ein Mensch entscheidet:** Keine Antwort der KI hebt eine Sperre auf. Ein schon abgegebenes Buch bleibt abgegeben.
- **Dasselbe Buch noch einmal:** Ist ein Buch gesperrt, ist jedes andere mit derselben ISBN auch gesperrt, bis du entscheidest, auch ein echtes Doppel. Bei Büchern, deren ISBN du gescannt hast, genügen gleicher Titel und Autor. Der Grund nennt, wo das andere laut Bestand steht. Solange das andere noch nicht eingeordnet ist, wartet auch dieses.
- **Was kein Foto zeigt:** Widmungen und Briefe erkennt man am Rücken nicht. Deshalb wird jedes Buch vor dem Einpacken kurz durchgeblättert.
- **Als Erinnerung:** Die Liste lässt sich mit Fotos und Begründungen als PDF sichern, auch wenn die Bücher weg sind.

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
- **Bewusst einfach:** Das Plugin speichert, gleicht ab und liefert aus. KI, Buchbestimmung und Bildverkleinerung laufen in Databricks, damit auch ein schwaches NAS genügt.

Das Plugin liest direkt über die [SQL-Schnittstelle](https://docs.databricks.com/gcp/en/dev-tools/sql-execution-tutorial) und die Dateischnittstelle von Databricks, nicht über die Databricks App. Der 24-Stunden-Stopp betrifft den Abgleich dadurch nicht.

### Regeln für die API

| Aufruf | Zweck |
| --- | --- |
| `GET /v1/info` | welches Backend, wie aktuell, welche Funktionen |
| `GET /v1/changes?since=…` | neue, geänderte und gelöschte Einträge |
| `POST /v1/events` | Änderungen aus der App: Notiz, Lesestatus, Korrektur, Status |
| `POST /v1/captures` | Aufnahmen hochladen: Kasten, Regalfoto oder Buch; Bilder einzeln, dann Abschluss |
| `GET /v1/results?since=…` | Rückmeldungen für den Posteingang |
| `GET /v1/shelves` | Regalplan: welche Kästen und Fächer es gibt und wo sie stehen |
| `GET /v1/images/{hash}` | Thumbnail in gewünschter Größe |
| `GET /v1/verkauf/vorschlaege` | Verkaufsweg je Buch; nur Databricks |
| `GET /v1/verkauf/listen` | ISBN-Listen; nur Databricks |
| `GET /v1/verkauf/besondere` | besondere Bücher; nur Databricks |
| `GET /v1/verkauf/kennzahlen` | Kennzahlen zum Verkauf; nur Databricks |
| `POST /v1/imports` | Datei einlesen, zuerst nur als Vorschau; nur Synology |
| `GET /v1/exports/{profil}` | Datei für BOOKcook oder andere Programme; nur Synology |

1. **Ein Vertrag:** Eine gemeinsame Beschreibung legt die API fest. Jedes Backend muss die automatischen Tests für alle Funktionen bestehen, die es anbietet.
2. **Fähigkeiten statt Sonderfälle:** Die App fragt über `info`, was das Backend kann. Sie enthält keine Abfragen wie „wenn Synology, dann“.
3. **Änderungen als Ereignisse:** Jede Änderung hat eine eigene Kennung. Sie darf doppelt oder über beide Backends ankommen und zählt trotzdem nur einmal.
4. **Eine Nummerierung:** Änderungsnummern für den Katalog vergibt nur die Pipeline, je Sammlung getrennt; sie passen daher auf beiden Seiten. Notizen und Lesestatus nummeriert das Synology selbst. Die App behält eigene Änderungen, bis die zuständige Seite sie bestätigt. Ein Wechsel des Backends verliert so nichts.
5. **Konflikte:** Bei Notizen und Angaben gilt die jüngste Änderung je Feld. Bestätigte Angaben schlagen immer die KI.
6. **Anmeldung getrennt:** Das Plugin gibt jedem Gerät einen eigenen Schlüssel. Die Databricks App verlangt eine [OAuth-Anmeldung](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/connect-local); ob das vom Handy aus bequem geht, zeigt der Zugriffstest vorab. Laut derselben Anleitung gilt die Anmeldung per Token für Adressen unter `/api/`. Deshalb ist der Pfad vor `/v1` einstellbar, und der Geräteschlüssel steht in einem eigenen Kopf, `X-Kolophon-Geraet`.
7. **Ein Zugang, eine Sammlung:** Jeder Schlüssel gilt für genau eine Sammlung. Das Synology und die Bibliotheks-App können andere Sammlungen gar nicht lesen.

## Databricks und Mistral

Databricks hostet laut [Dokumentation](https://docs.databricks.com/aws/en/large-language-models/ai-query) kein Mistral-Modell. Mistral Large 4 wird daher über die Mistral-API angebunden. Das ist der erste technische Test, weil die kostenlose Free Edition den Internetzugriff einschränkt.

| Punkt | Stand laut Dokumentation | Folge für das Konzept |
| --- | --- | --- |
| Anbindung | Databricks erlaubt [eigene Anbieter](https://docs.databricks.com/aws/en/ai-gateway/model-provider-services) mit Adresse und Schlüssel | Mistral ruft nur die Pipeline auf, also muss Databricks Mistral selbst erreichen |
| Internetzugriff | [Free Edition](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations): nur freigegebene Domains, ohne Liste | Mistral, Kataloge und Buchdienste einzeln prüfen |
| Kontingent | Free Edition: bei Überschreitung Stopp für den Tag, in Extremfällen für den Monat | in Etappen verarbeiten, Fortschritt speichern |
| Nutzung | Free Edition: nur nicht kommerziell | für den Privathaushalt gedacht |
| Bilder | [Mistral](https://docs.mistral.ai/resources/known-limitations): 20 MB je Bild, PNG, JPEG, WebP oder GIF; große Bilder werden verkleinert | Böden in Ausschnitten senden, Rücken einzeln lesen |

**KI-Kosten:** grob 30 bis 45 US-Dollar für 3.000 Bücher. Es gilt das Ausgabenlimit, das bei Mistral eingestellt ist; ein eigenes Tageslimit gibt es nur auf Wunsch in `config/ki.toml`. Annahmen: [0,70 US-Dollar je Million Eingabe-Token und 2,10 US-Dollar je Million Ausgabe-Token](https://openrouter.ai/mistralai/mistral-large-4-0), rund 3.000 Eingabe- und 4.000 bis 6.000 Ausgabe-Token je Buch. Im Bulk-Modus ist es wegen der Überlappung etwa das Zwei- bis Dreifache. Databricks-Kosten sind nicht enthalten.

**Lokal betreiben:** Die Gewichte von Mistral Large 4 sind offen, das Modell ist mit rund einer Billion Parametern aber zu groß für einen Heimserver. Die Modellanbindung bleibt deshalb austauschbar, damit später ein kleineres lokales Modell passt.

**Größe:** 3.000 Bücher sind rund 120 Regalfotos oder einige hundert Bilder im Bulk-Modus. Databricks ist dafür technisch nicht nötig. Die Logik liegt daher in einem normalen Python-Paket, das auch ohne Databricks läuft.

## Grenzen

Die Pipeline sortiert vor, sie ermittelt keine verbindlichen Verkaufspreise.

- **Ausgabe:** Am Buchrücken steht keine ISBN. Bei mehreren Ausgaben entscheidet erst der Barcode.
- **Zustand:** Vergilbung, Widmungen und Wasserschäden sind am Rücken kaum zu sehen. Der Buch-Scan zeigt den Einband, aber nicht die Innenseiten.
- **Preise:** Ob ein Ankäufer eine Preisschnittstelle anbietet, ist nicht geprüft. Vorgesehen ist der Vergleich über [Sell4More](https://sell4more.de/), per Scan oder mit Listen bis 100 EANs.
- **Lücken:** Hefte ohne Rückentext, quer liegende Stapel und zweite Reihen brauchen eigene Fotos.

## Umsetzung

Das MVP entsteht in zwei Phasen: zuerst lokal, dann in der Cloud ([Entscheidung 0014](entscheidungen/0014-zuerst-lokal-dann-cloud.md)). Die Bibliothek folgt danach.

**Umfang des MVP (Annahme, siehe offene Fragen):** eine Sammlung erfassen, prüfen und verkaufen, mit der Liste besonderer Bücher. Dazu gehören Barcode-Scan, Bestätigen und Entscheiden in der App, denn ohne Barcode gibt es keine ISBN-Liste. Nicht dabei sind die Buch-Automatik, das Synology-Plugin, die Bibliotheks-App und BOOKcook.

### Vorab: Zugriff testen

Ein kleiner Test in Databricks, bevor viel gebaut ist: Erreicht der Zugang Mistral und die Kataloge, und klappt die Anmeldung an einer Databricks App vom Handy aus? Außerdem zeigt er, welche Spark-Version Serverless-Version 5 verwendet. Phase 1 wartet nicht auf das Ergebnis. Es entscheidet, wie Phase 2 aussieht:

| Ergebnis | Weg in Phase 2 |
| --- | --- |
| alles erreichbar | Übertragung wie unten beschrieben |
| Mistral oder Kataloge gesperrt | bezahlter Zugang oder ein Bildmodell, das Databricks selbst anbietet; bis zu deiner Entscheidung bleibt der Betrieb lokal |
| Anmeldung vom Handy unpraktisch | anderen Zugang für die App suchen, bevor sie umgestellt wird |

### Phase 1: lokal

Alles läuft am eigenen Rechner, nur Mistral und die Kataloge werden über das Netz gefragt. Womit Databricks nachgebildet wird, steht in der [Architektur](architektur.md#lokale-umgebung).

1. **Lokale Umgebung:** Ein Befehl startet ein dünnes Gerüst. Ein künstlicher, per Skript erzeugter Testkasten läuft mit einer nachgestellten KI-Antwort durch alle Schichten, auch wenn die Schritte noch wenig können. Ein zweiter Lauf ändert nichts. Bevor echte Daten entstehen, schließt Git alle lokalen Datenordner aus.
2. **Pilot:** Er braucht noch keine App. Zehn unterschiedliche Böden, mit der normalen Kamera fotografiert, etwa 250 Bücher, mit mindestens 20 Büchern je Hauptsprache: Deutsch, Englisch, Französisch und Russisch. Andere Sprachen kommen nur vereinzelt vor und bekommen vorerst kein eigenes Urteil. Freistellen, lesen, bestimmen und von Hand prüfen. Einen Kasten zusätzlich im Bulk-Modus nachstellen und Zeit und Trefferquote vergleichen. Beim Einlesen werden Ortsdaten entfernt, bevor ein Foto gespeichert oder an Mistral geschickt wird.
3. **Entscheidung:** Vorschlag für die Schwelle: je Sprache mindestens 90 % der Titel richtig, wobei falsche, erfundene und übersehene als nicht richtig zählen, und höchstens 2 % erfundene Titel.
4. **Stichprobe Verkauf:** 50 Bücher aus dem Pilot scannen. Ankaufsquote und angebotene Preise setzen die Grenzwerte der Zuteilung.
5. **Erfassungs-App, erste Version:** Standort, Foto, Warteschlange und Rückmeldung je Boden. Backend ist das Programm der späteren Databricks App, das vorerst am eigenen Rechner läuft; die gemeinsame API steht von Beginn an. Bewährt sich der Bulk-Modus im Pilot, kommt er gleich mit, weil er am meisten Zeit spart.
6. **Verkauf:** Bronze und Silber für alles, dann der Gold-Layer Verkauf mit der Liste besonderer Bücher. Dazu kommt die zweite Version der App: Barcode scannen, Ausgaben bestätigen, Bücher vormerken und über besondere entscheiden.
7. **Export und Import:** Ein Werkzeug sichert eine Sammlung vollständig und spielt sie in eine leere Umgebung ein. Es dient der Sicherung und später der Übertragung.

Ist die Zeit knapp, reichen für die Aufnahme zunächst die normale Kamera und QR-Etiketten im Bild. Die Erfassungs-App kommt dann später, der Funktionstest und Phase 2 ebenso.

**Funktionstest als Übergang:** Phase 2 beginnt, wenn lokal alles davon stimmt:

- Ein echter Kasten läuft vom Foto am Handy über den Barcode-Scan bis zur ISBN-Liste durch.
- Ein zweiter Lauf mit denselben Eingaben ändert nichts, auch keine bestätigte Korrektur.
- Netzausfall und Neustart während des Uploads verlieren kein Foto.
- Mindestens ein vorgemerktes Buch ist dabei, und es steht in keiner Verkaufsliste.
- Eine exportierte Sammlung ist nach dem Import in eine leere Umgebung vollständig.
- Die Trefferquote aus Schritt 3 ist erreicht.

### Phase 2: Übertragung in die Cloud

1. **Einrichten:** Schemas, Bildspeicher, Datenbank und Jobs entstehen aus dem Code im Repository. Geheimnisse werden einmal von Hand hinterlegt.
2. **Anmeldung:** Die App bekommt die OAuth-Anmeldung an Databricks, die lokal nicht nötig war.
3. **Testkasten:** Der künstliche Kasten aus Phase 1 läuft in einer eigenen Testsammlung. Dabei werden Anmeldung, Kontingent, Laufzeit und der 24-Stunden-Stopp geprüft.
4. **Lokal anhalten:** Es wird nichts mehr erfasst oder entschieden. Die Warteschlangen am Handy sind leer, alle Jobs fertig.
5. **Übernehmen:** Das Werkzeug aus Phase 1 kopiert die ganze Sammlung unverändert: Fotos, alle Schichten und die Datenbank des Servers, mit denselben Kennungen und Änderungsnummern. So gehen auch Vormerkungen von Hand, Standorte, gescannte ISBNs und Pakete mit. Nur die Geräteschlüssel werden neu vergeben.
6. **Vergleichen:** Anzahl und Inhalt stimmen in jeder Tabelle überein, besonders bei den vorgemerkten Büchern. Zur Probe berechnet die Cloud Silber und Gold aus den gespeicherten Antworten in ein eigenes Schema noch einmal, ohne neue Aufrufe an KI oder Kataloge. Jede Abweichung wird erklärt oder behoben.
7. **Umstellen:** Die Erfassungs-App bekommt die neue Adresse und einen neuen Schlüssel, die lokalen Schlüssel werden gesperrt. Ab dann wird nur noch in der Cloud erfasst.
8. **Dashboard:** Die Kennzahlen gibt es lokal schon als Abfragen, die Seiten dazu entstehen erst in Databricks.

**Rückweg:** Bis zur ersten Aufnahme in der Cloud genügt es, die App zurückzustellen. Danach holt dasselbe Werkzeug den Stand aus der Cloud zurück. Die lokale Kopie bleibt, bis du sie ausdrücklich zum Löschen freigibst.

Übernahme und Umstellung im echten Bestand brauchen deine ausdrückliche Freigabe.

### Nebenher: digitaler Zwilling

Jede Stufe ist für sich nützlich. Die erste eilt, denn was nicht mitgeschrieben wird, fehlt für immer.

1. **Mitschreiben:** Die Pipeline hebt Fragen, Überlegungen, Prompts, Zuordnungen und Läufe auf. Fertig, wenn ein zweiter Lauf nichts ändert und nach einer Korrektur die frühere Frage noch dasteht.
2. **Ansehen:** je Buch eine Seite. Fertig, wenn ein Buch mit Fehlversuch, Korrektur und Umzug alles davon in der richtigen Reihenfolge zeigt.
3. **Trainingsdaten:** Beispiele je Aufgabe. Fertig, wenn kein Werk in beiden Teilen steht und nichts Unbestätigtes als richtig gilt.
4. **Später:** Lebenslauf in der App, Bilder aus dem Serien-Scan.

### Danach: Bibliothek

Vorgezogen sind der Regalplan und das Scannen in eine leere Bibliothek, damit der Katalog schon während des MVP entsteht.

Synology-Plugin mit Abgleich, Import und Export für BOOKcook, Gold-Layer Bibliothek mit Cover und Klappentext, danach die Bibliotheks-App: zuerst Katalog, Buchseite, Standort und einfacher Buch-Scan, dann Leseliste und Inventur.

Die Regel für umgestellte Bücher kommt früher, sobald es den Regalplan gibt: Sie ist fertig, wenn ein Kasten, der nach dem Umstellen einiger Bücher noch einmal fotografiert wird, kein Buch doppelt anlegt und zwei echte gleiche Exemplare zwei bleiben.

## Offene Fragen

1. Erreicht die kostenlose Databricks-Version Mistral und die Buchkataloge?
2. Welcher Katalog eignet sich für Spanisch?
3. Soll eine Sammlung als Ganzes digital erhalten bleiben, auch wenn die Bücher abgegeben sind? Bis zur Antwort bleiben die digitalen Zwillinge samt Fotos.
4. Welche Bücher müssen vor dem Verkauf aufgeschlagen werden, etwa wegen Widmungen oder eingelegter Briefe?
5. Welcher Fehler wiegt schwerer: ein wertvolles Buch verschenkt oder hundert wertlose einzeln geprüft?
6. Wie sieht eine echte Exportdatei aus BOOKcook aus: Feldnamen, Zeichensatz, Cover?
7. Welche Lizenz soll gelten?
8. Umfasst das MVP nur Erfassung und Verkauf, oder gehört ein Teil der Bibliothek dazu?
9. Wird schon in Phase 1 wirklich verkauft, oder erst nach der Übertragung?
10. Wie streng sind die Schwellen im Pilot? Bei 20 Büchern je Sprache ist jeder Fehler schon fünf Prozentpunkte wert, „höchstens 2 % erfunden“ heißt dort also: keiner.
