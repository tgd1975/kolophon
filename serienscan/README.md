# Serien-Scan

Ein Buch nach dem anderen vor die Webcam halten, ohne dazwischen etwas anzutippen. Das Programm liest den
Strichcode oder die gedruckte ISBN, ordnet sie dem schon erfassten Buch im Kasten zu und meldet das an den Server.
Ohne Fotos, in einem Kasten ohne fotografiertes Buch, legt jede ISBN ein neues Buch im gewählten Fach an.
Stehen mehrere ISBN am Buch, fragt es kurz, welche gilt.
Hefte ohne ISBN erkennt es an der ISSN oder der Reclam-Nummer und sammelt sie für den Schluss.
Läuft unter Linux. Solange die Kamera läuft, schaltet es das Notebook auf das Energieprofil „performance“, der Lüfter
wird dann hörbar; abschalten lässt sich das mit `energieprofil` in `config/serienscan.toml`. Mit dem
[Server](../server/README.md) spricht es nur über den [Vertrag](../contracts/README.md).

## Starten

1. Der Server läuft, am einfachsten im [Dauerbetrieb](../betrieb/README.md), sonst von Hand
   ([server/README.md](../server/README.md)), oder `--alles` startet ihn mit (siehe unten).
2. Einmal je Sammlung einen eigenen Geräteschlüssel erzeugen. Er bestimmt die Sammlung.

   ```sh
   uv run --project server kolophon-server schluessel-erzeugen <sammlung> --name "Serienscan"
   mkdir -p ~/.config/kolophon
   touch ~/.config/kolophon/serienscan.token
   chmod 600 ~/.config/kolophon/serienscan.token
   ```

   Die Datei in einem Editor öffnen und den Schlüssel hineinschreiben, sonst nichts. Nie auf der Befehlszeile
   eingeben: Er bliebe in ihrem Verlauf. Der Schlüssel einer weiteren Sammlung kommt in eine eigene Datei, deren
   Name ebenso beginnt und endet, etwa `serienscan-zweite.token`.
3. Im Haupt-Ordner:

   ```sh
   uv run --project serienscan kolophon-serienscan
   ```

   Die Seite öffnet sich im Browser. Beenden mit Strg+C. Die ausgegebene Adresse gilt nur einmal; im selben
   Browser geht es danach ohne sie unter `http://127.0.0.1:8765`, sonst das Programm neu starten. Ein zweiter Lauf
   mit demselben Datenordner wird abgewiesen.

### Alles mit einem Befehl

```sh
uv run --project serienscan kolophon-serienscan --alles
```

Das startet die [lokale Umgebung](../lokal/README.md) und den Server, falls sie nicht laufen, dann den Serien-Scan.
Beim Beenden, auch durch Schließen des Terminals, endet nur, was dieser Befehl gestartet hat: zuerst der Server, dann
die Umgebung. Läuft am Port aus `--server` schon ein Server oder führt ihn ein Benutzerdienst `kolophon-server`, wird
er nur benützt; ebenso eine laufende Umgebung. `--umgebung test` nimmt die Testumgebung, ohne Angabe ist es der echte
Bestand. Ist `--umgebung` genannt, wird ein laufender Server nur benützt, wenn sein Prozess nachweislich dieselben
Angaben zum Bestand hat wie `kolophon-lokal status --env`; sonst, auch solange der Dienst noch nicht antwortet,
bricht das Programm ab und startet nichts. Auch der selbst gestartete Server wird so geprüft, falls inzwischen ein
anderer am Port ist; dann endet der eigene wieder, und die Umgebung bleibt, solange der andere läuft. Neben dem
[Dauerbetrieb](../betrieb/README.md) braucht die Testumgebung einen eigenen Port, etwa
`--umgebung test --server http://127.0.0.1:8001`; führt der Dauerbetrieb selbst die Testumgebung, `--alles` nicht
verwenden, während er hochfährt. Die Ausgabe des Servers steht in `server.log` im Datenordner. Der Server erbt die Umgebung der Befehlszeile, etwa `MISTRAL_API_KEY`; selbst lädt `--alles` keinen Schlüssel für die KI.
Sammlung und Geräteschlüssel müssen schon angelegt sein.

### Mehrere Sammlungen

Mit mehreren Schlüsseln stehen die Sammlungen zur Wahl, und die aktive steht groß in der Kopfzeile. Vorgewählt ist die
zuletzt gewählte. Gewechselt wird in der Auswahl, also nicht während des Scannens. Was für eine Sammlung wartet,
geht nur mit ihrem Schlüssel hinaus, auch wenn inzwischen eine andere gewählt ist. Von selbst gefundene Schlüssel
gehen nur an den eigenen Rechner; für einen anderen `--server` die Datei mit `--schluesseldatei` nennen. Ein gefundener
Schlüssel, der nicht gilt, etwa der zum anderen Datenbestand, wird mit einer Meldung übergangen, solange ein anderer
gilt.

## Regal anlegen

„Regal anlegen“ fragt nach Wohnung, Zimmer, Name, der Zahl der Kästen und der Fächer je Kasten. Bekannte Wohnungen und
Zimmer werden vorgeschlagen, neue lassen sich eintippen, auch die Wohnung. Eine Zeichnung zeigt, wie das Regal wird. Jeder Kasten lässt
sich einzeln berichtigen:

- **Fächer** und **Aufsatz:** Ein Aufsatz verlängert seinen Kasten, seine Fächer zählen oben mit.
- **Bücher obenauf:** ein eigenes Fach „obenauf“.
- **Steht** am Boden oder auf einem anderen Kasten: Ein daraufgestellter Kasten ist ein eigener.
- **Gibt es schon?** Ein Kasten, den es schon gibt, etwa einer mit Büchern, wird mit seinen Fächern übernommen. Steht
  er in einem anderen Regal, warnt das Programm und stellt ihn erst mit „Trotzdem umstellen“ um.

Die Kennungen von Kasten und Fach, etwa `R1-A` und `B3`, vergibt das Programm, nie eine, die je vergeben war
([Vertrag](../contracts/README.md)). „Regal ändern“ berichtigt ein Regal; was nicht geändert wird, behält seinen
Platz.

Was Bücher oder wartende Scans trägt, bleibt: Ein solches Fach oder ein solcher Kasten lässt sich nicht wegnehmen,
das Formular nennt die Zahl („In Fach 2 stehen 3 Bücher.“). Ein leeres Fach, das in derselben Bearbeitung wieder
dazukommt, behält seine Kennung. „Regal entfernen“ fragt nach und geht nur, wenn in keinem Kasten etwas steht, so
verschwindet auch ein Regal, dessen Kästen alle umgestellt sind.

Der Plan geht wie jeder Scan über die Warteschlange; lehnt ihn der Server ab, steht das bei der Auswahl und lässt
sich dort ausblenden. Während des Scannens ändert sich der Plan nicht. Kennt der Server keinen Regalplan, fehlt „Regal anlegen“.

## Scannen

1. **Fach antippen**, in der Zeichnung des Regals. Alle folgenden Bücher gehören dorthin, bis ein anderes Fach
   angetippt wird, auch während des Scannens unter dem Kamerabild. Das gewählte Fach steht groß darüber. Kästen, die
   in keinem Regal stehen, und Sammlungen ohne Plan haben je Kasten einen Knopf. In der Zeichnung steht je Kasten,
   was noch offen ist: Fragen, Hefte ohne ISBN und Bücher ohne Scan. Ab hier ist nichts mehr zu tun als Bücher
   hinzuhalten.
2. **Buch vor die Kamera:** am besten ins Kernfenster („am besten hier“), der größere Rahmen geht auch. Aus der
   Hand rund 15 cm Abstand, still halten. Im [Scan-Karton](../gestell/README.md) liegt das Buch mit der Rückseite
   nach unten auf dem Fenster, 12 cm über der Kamera; nach dem Wechsel zwischen Hand und Karton einmal „Neu
   scharfstellen“ antippen. Stehen Strichcode und eine andere gedruckte ISBN im selben Bild, gilt der Strichcode.
   Lässt sich neben einer ISBN eine zweite nur halb lesen, wartet das Programm einige Versuche und Sekunden und
   nimmt dann die lesbare: Manche ist falsch gedruckt. Ein lesbarer Strichcode zählt sofort. Bringt der Rotkanal
   nichts, etwa bei zarter roter Schrift, versucht es das Programm auch mit dem Grünkanal.
   Die Töne:

   | Ton | Bedeutet |
   | --- | --- |
   | ein hoher | gescannt |
   | zwei tiefe, raue | unklar, Frage am Schluss; bei mehreren ISBN steht die Auswahl sofort da |
   | zwei kurze mittlere | schon gescannt oder steht schon bei den offenen Fragen oder in der Liste |
   | drei weiche, abwärts | keine ISBN, weglegen: Das Heft steht in der Liste |

   Passt keine ISBN im Kasten, fragt das Programm die Kataloge nach Titel und Autor. Der Ton kommt dann ein paar
   Sekunden später, das nächste Buch kann sofort davor. Ist dann schon ein anderer Kasten dran, bleiben Meldung und
   Ton aus; zugeordnet oder bei den offenen Fragen notiert wird im Kasten, in dem gescannt wurde.

   **Mehrere ISBN an einem Buch.** Steht direkt bei einer gedruckten Nummer, dass sie zu einer anderen Ausgabe
   gehört, fällt sie weg: „ISBN der Originalausgabe“, „Nummer des Originals“, E-Book, ePUB, PDF oder
   Gesamtwerk, in derselben Zeile oder als Beschriftung mit Doppelpunkt oder „ISBN“ unmittelbar davor. Bleibt
   eine übrig, zählt sie wie jede andere. „Originalausgabe“ allein, „Titel der Originalausgabe: …“, „Gesamtausgabe“
   oder „auch als E-Book erhältlich“ schließen nichts aus: Im Zweifel fragt das Programm.

   Bleiben mehrere übrig, gedruckt oder als Strichcodes, steht nach zwei Lesungen je Nummer ein Knopf da,
   mit Titel, Verlag und Jahr, sobald ein Katalog sie genannt hat (was fehlt, wird beim Start und bei „Fertig“
   noch einmal gefragt). Antippen oder die Taste 1, 2, … wählt; ab da läuft die Nummer wie jeder Scan. Ohne Wahl
   gilt keine als gescannt, und nichts geht an den Server. Das Scannen läuft weiter.

   - **Eine Frage verschwindet nur durch die Wahl oder „Verwerfen“.** Wird danach eine ihrer Nummern einzeln
     gezählt, zählt sie für das Buch vor der Kamera, und bei der Frage steht neben ihr „schon gescannt“. War es
     dasselbe Buch, etwa umgedreht, wird die Frage verworfen.
   - **Hat ein Buch mehrere gezeigt, zählt aus dem Aufdruck keine von selbst**, auch wenn die Texterkennung
     danach nur noch eine sieht. Das gilt auch, wenn davor schon eine gezählt wurde: Dann kommt die Frage mit
     „schon gescannt“. Ein einzelner Strichcode zählt weiterhin sofort.
   - **Beim nächsten Buch gilt alles neu.** Erkannt wird es daran, dass sich etwas bewegt hat und danach das Bild
     deutlich andere Farben hat, der leere Karton zu sehen ist oder keine der bisher gesehenen Nummern mehr dasteht.
     Nur zurechtgerückt gibt keine zweite Frage. Bei einem Buch mit drei ISBN kann deshalb die dritte, erst nach
     einer Bewegung gelesene, von selbst zählen.
   - **Gleich aussehende Bücher**, etwa zwei weiße Impressumseiten, die direkt getauscht werden, hält das Programm
     für eines, solange eine Nummer gleich bleibt: Dieselben Nummern geben keine zweite Frage und keinen Ton, und
     nach der Wahl zählt eine schon gesehene Nummer am nächsten Blatt nicht. Dazwischen den leeren Karton zeigen.
     Das hilft nur, wenn er deutlich anders aussieht als die Seite.
   - Nach der Wahl wird das liegende Buch nicht noch einmal gefragt. Wird es wieder aufgelegt, kann die Frage
     wiederkommen, mit „schon gescannt“ bei der gewählten Nummer.

   **Liegt nach „Fertig“ das letzte Buch noch da** und geht es in einem anderen Fach oder Kasten weiter, zählt es
   nicht noch einmal: „Schon gescannt“, solange seit dem Neustart der Kamera nichts anderes zu sehen war. Ein zweites
   Exemplar derselben ISBN erst nach dem leeren Karton oder einem anderen Buch zeigen.

   **Offene Fragen** stehen während des Scannens als Knopf unter dem Zähler, etwa „2 offene Fragen“. Antippen
   beendet das Scannen wie „Fertig“ und zeigt sie; mit „Weiter scannen“ geht es zurück. Fragen anderer Kästen stehen
   am Schluss darunter, je Kasten ein Knopf. Wer so einen Kasten im Regalplan ansieht, wählt zum Weiterscannen
   wieder ein Fach.

   **Hefte ohne ISBN** meldet das Programm erst, wenn es mehrmals dieselbe Nummer und keine ISBN gesehen hat:
   - eine ISSN, als Strichcode (beginnt mit 977) oder gedruckt mit „ISSN“,
   - eine Reclam-Nummer hinter „Bestell-Nr.“ oder „Universal-Bibliothek Nr.“; „Reclam“ oder „Universal-Bibliothek“
     muss im Bild stehen.

   Steht eine ISBN am Heft, zählt nur sie; zeigt sie sich erst danach am selben liegenden Heft, verschwindet der
   Eintrag wieder. Ein Strichcode, der mit 4 beginnt, sagt nichts.

   Bei einem Buch mit Reclam-Nummer zuerst die Seite mit der ISBN zeigen. Wird nach dem Umdrehen die ISBN gescannt,
   die zur Nummer gehört, verschwindet der Eintrag im selben Kasten von selbst; bleibt einer übrig, am Schluss
   abhaken.
3. **Fertig** gibt die Kamera frei. Jetzt stehen da, zuoberst die offenen Fragen:
   - die **offenen Fragen**: das richtige Rückenbild antippen, „Neues Buch“ oder „Verwerfen“. „Neues Buch“ fehlt, wenn ein
     Buch ohne Scan diese ISBN hat: Der Server ordnet den Scan ihm zu. Bei mehreren ISBN steht dieselbe Auswahl wie
     beim Scannen da, dazu „Verwerfen“; die Zifferntasten gelten für die oberste. Steht die ISBN schon in einem anderen
     Kasten, nennt die Frage den Ort und fragt, ob es ein zweites Exemplar ist: „Neues Buch“ oder „Verwerfen“, die
     übrigen Bücher ohne Scan sind zugeklappt. Wurde das Buch nur umgestellt, ist vorerst „Verwerfen“ richtig; das
     Umstellen kommt später (#77). „Neues Buch“ ist eine ausdrückliche Wahl: Der Server legt dann ein eigenes Buch an,
     ohne ein umgestelltes zu suchen ([Vertrag](../contracts/README.md), „Umgestellt oder doppelt“),
   - die **Hefte ohne ISBN**: je Nummer ein Eintrag, bei einer ISSN mit dem Namen der Reihe, falls die
     Zeitschriftendatenbank sie kennt. Kennt ein Katalog die Reclam-Nummer, steht ein Vorschlag mit Titel und Autor
     dabei: Das Rückenbild antippen bestätigt Titel, Autor, Reihe und Nummer beim Buch, sonst nichts. Eine Nummer war
     früher manchmal ein anderes Werk, darum entscheidet immer ein Mensch. Bücher mit Scan oder mit Angaben von Hand
     stehen nicht zur Wahl. Ist das Heft nicht dabei, muss es erst fotografiert werden. „Abhaken“ nimmt es aus der
     Liste; bis dahin bleibt es dort, auch nach einem Neustart,
   - die Bücher **noch ohne Scan** mit Rückenbild, Boden und Platz. Hat ein Buch keine lesbare ISBN, lässt sich hier
     die Ausgabe wählen und mit „Übernehmen“ senden. Als gescannt gilt es damit nicht und kommt in keine ISBN-Liste,
   - unter **Wartet am Server** die neuen Bücher, die der Server angenommen, aber noch nicht angelegt hat. „Nicht mehr
     merken“ nimmt eines aus dieser Liste; gesendet bleibt es.

Ein neues Buch legt der Server erst an, wenn am Kasten keine Aufnahme mehr wartet und bei keinem Buch dort ohne Scan
eine Katalogabfrage oder die Wahl der Ausgabe aussteht. Bis dahin bleibt der Scan offen.

Stehen zwei gleiche Bücher ohne Scan im Kasten, fragt das Programm am Schluss, welches es war. Das andere danach mit
„Weiter scannen“ noch einmal hinhalten und am Schluss ebenso antippen.

„Spiegeln“ dreht nur die Anzeige. Die Schärfe wird beim ersten Buch einmal eingestellt: dafür das Buch rund zehn
Sekunden still liegen lassen oder halten. Fest wird nur, was nah genug für ein Buch ist (bis rund 15 cm) und in
beide Richtungen gleich gemessen wurde; das ist dann gemerkt, auch ohne gelesene ISBN, und gesucht wird nie mehr von
selbst. Sonst gilt der Wert vorläufig: gemerkt erst nach einer gelesenen Nummer, ohne die wird nach kurzer Zeit noch
einmal gesucht. „Neu scharfstellen“ stellt neu ein; dazu rät das Programm, wenn mehrere Bücher hintereinander
unscharf waren. Verlangt der Browser noch einen Klick für den Ton, steht oben „Ton einschalten“.

Werden neue Fotos erst während des Scannens verarbeitet, holt „Anderer Kasten“, mit Regalplan „Anderes Fach“, den
Bestand neu.

## Womit die Texterkennung rechnet

Die gedruckte ISBN liest das Programm mit OpenVINO; geht das nicht, mit onnxruntime, beides mit denselben Modellen.
Die eingebaute Grafikeinheit wäre schneller, blieb beim Messen aber mehrmals hängen, auch ohne Fehlermeldung; deshalb
rechnet nur der Prozessor. Fällt OpenVINO während des Scannens aus, übernimmt onnxruntime, bis zum Beenden. Welcher
Weg liest, steht in der Ausgabe. Ändern oder abschalten lässt sich das mit `ocr_wege` in `config/serienscan.toml`. Mit
OpenVINO belegt das Programm rund 700 MB Arbeitsspeicher, mit onnxruntime rund 270.

Die übersetzten Modelle liegen in `~/.cache/kolophon/openvino` (oder unter `KOLOPHON_CACHE`); der Ordner darf jederzeit
gelöscht werden, danach dauert der nächste Start einmal länger. Liest das Programm auf einmal keinen Aufdruck mehr,
hilft ebenfalls, ihn zu löschen: Ein beschädigter Zwischenspeicher fällt OpenVINO nicht immer auf. Die Meldungen, die
OpenVINO sonst beim Laden an Google Analytics schickt, sind abgeschaltet.

## Wie zugeordnet wird

Die Regel steht in [`core/serienscan.py`](../core/src/kolophon_core/serienscan.py): Fachlogik, ohne Kamera und
Server testbar; soll das Handy sie bekommen, kommt die Regel vorher in den [Vertrag](../contracts/README.md). Der
Reihe nach: die geltende ISBN, die möglichen Ausgaben, Titel und Autor laut Katalog. Von selbst zugeordnet wird nur,
wenn genau ein Buch ohne Scan passt; über den Titel nur, wenn auf beiden Seiten ein Autor bekannt ist und kein Mensch
dem Buch eine Ausgabe mit anderer ISBN bestätigt hat. Dieselbe ISBN noch einmal ändert nichts. Passt dann noch ein
zweites Buch ohne Scan, wird am Schluss gefragt. Gesucht wird im ganzen Kasten, nicht nur im gewählten Fach. Bücher
ohne Raumangabe gehören zu jedem Raum ihres Kastens; gibt es einen Regalplan, wird der Raum weder gesendet noch
verglichen.

**Ohne Fotos** gibt es nichts zuzuordnen: Hat der gewählte Kasten kein fotografiertes Buch, legt eine ISBN, die
nirgends passt, ein neues Buch im gewählten Fach an („Neues Buch“). Kennt die Sammlung die ISBN schon in einem anderen
Kasten, fragt das Programm: Das Buch ist vielleicht umgestellt. Dieselbe ISBN noch einmal im selben Kasten ist
„Schon gescannt“; ein zweites Exemplar lässt sich so nicht anlegen. In einem Kasten mit fotografierten Büchern fragt
das Programm bei einer unbekannten ISBN, auch in einem leeren Fach.

Für Hefte ohne ISBN stehen die Regeln in [`core/hefte.py`](../core/src/kolophon_core/hefte.py). Zur Reclam-Nummer
rechnet das Programm die ISBN nur, um die Kataloge zu fragen; als ISBN des Hefts sendet es sie nie.

## Wie lange das Erkennen dauert

Bei jedem Buch läuft eine Zeitmessung mit, vom Auflegen bis zum Erkennen, auch wenn nichts erkannt wurde. Einzuschalten
ist nichts. So zeigt sich, wo das Lesen besser werden kann und ob eine Änderung etwas gebracht hat:

```sh
uv run --project serienscan kolophon-serienscan --auswertung
```

Je Tag steht da, wie viele Bücher erkannt wurden und wie schnell, getrennt nach Strichcode und gedruckter ISBN, welche am
längsten gebraucht haben und woran es lag. Gründe nennt das Programm ab 3 Sekunden und wenn nichts erkannt wurde:

- **am Buch:** zwei verschiedene ISBN (wo gefragt wurde, steht das immer dabei), nur eine ISSN oder Reclam-Nummer, Text ohne Nummer, gar kein Text
- **am Bild:** unscharf, zu dunkel, Lichtfleck, nicht ruhig, Strichcode zu klein, zu groß oder unlesbar
- **am Lesen:** Nummer falsch oder unvollständig gelesen, Texterkennung zu langsam, Rechner ausgelastet, Schärfe gesucht

Die Ausgabe und die Dateien in `messung/` nennen ISBN aus dem Bestand: nicht veröffentlichen, auch nicht in einem Issue.

Dass ein Buch daliegt, erkennt das Programm am Unterschied zum leeren Karton, ohne Strichcode. Das leere Bild lernt es
selbst. Liegt beim Start schon ein Buch da, fehlt dieses in der Messung. Bücher dürfen ohne Pause aufeinander folgen.
Wird ein noch nicht erkanntes Buch umgedreht, stehen dafür zwei Einträge da. Liegt ein ähnlich gefärbtes Buch ohne
Pause auf einem nicht erkannten, zählen beide als eines; kurz den leeren Karton zeigen trennt sie. Ruht die Hand
länger als 2 Sekunden über dem Buch, kann sie als eigener Eintrag dastehen. Aus der Hand, mit bewegtem Hintergrund,
ist die Messung ungenauer.

## Was gespeichert wird

Kein Kamerabild. Unter `data/serienscan/` (von Git ausgeschlossen, nur für dich lesbar):

| Ort | Inhalt |
| --- | --- |
| `offen/` | je Scan oder offener Frage eine Datei, sofort beim Lesen geschrieben; auch eine offene Auswahl zwischen ISBN |
| `gesendet/` | vom Server angenommen; gilt hier, bis sein Stand jünger ist als die Annahme, neue Bücher bis zum angelegten Exemplar |
| `abgelehnt/` | endgültig abgelehnt, mit der Meldung, auch ein widersprüchlicher Regalplan |
| `hefte/` | je Heft ohne ISBN eine Datei, bis es abgehakt oder zugeordnet ist; gesendet wird sie nie |
| `messung/` | je Tag eine Datei, je aufgelegtem Buch eine Zeile: ISBN, Zeiten, Gründe, Bildwerte und was zuletzt nach einer Nummer aussah, ohne die übrigen Wörter – das kann auch eine Telefonnummer oder ein Datum sein; gesendet wird sie nie, löschen darf man sie jederzeit |
| `geraet` | Kennung dieses Rechners; der Server bindet den Geräteschlüssel an sie |
| `einstellungen.json` | Schärfe, Spiegelung, zuletzt gewählte Sammlung und je Sammlung Kasten und Fach |
| `server.log` | mit `--alles`: die Ausgabe des Servers, bei jedem Start neu, nur für dich lesbar |
| `sperre` | solange ein Programm läuft, gesperrt; bleibt liegen und schadet nicht |

Beim Beenden nennt das Programm, was noch offen ist, auch jede Auswahl zwischen ISBN. Nach einem Abbruch macht ein
neuer Start dort weiter. Ist der Server nicht erreichbar, wartet alles und geht später
hinaus. Wer den Ordner löscht, verliert Wartendes und braucht einen neuen Geräteschlüssel.

Das Lesen läuft am eigenen Rechner. Ins Netz geht nur die Nummer, ohne Angaben zu dir oder zum Bestand: die ISBN an
die Kataloge aus [`config/kataloge.toml`](../config/kataloge.toml), die ISSN an die Zeitschriftendatenbank.

## Optionen

| Option | Bedeutung |
| --- | --- |
| `--server` | Vorgabe `http://127.0.0.1:8000`; ein anderer Rechner nur mit `https` |
| `--schluesseldatei` | je Sammlung eine Angabe; Vorgabe alle `~/.config/kolophon/serienscan*.token`, nur für den eigenen Rechner; statt der Dateien geht `KOLOPHON_GERAETESCHLUESSEL`, dann nur diese eine Sammlung |
| `--alles` | Umgebung und Server mitstarten, falls sie nicht laufen, und nur das selbst Gestartete beenden |
| `--umgebung` | mit `--alles`: `test` oder `echt` (ohne Angabe); genannt, gilt ein laufender Server nur mit Nachweis |
| `--daten` | Vorgabe `data/serienscan`; im Repository nur unter `data/` erlaubt |
| `--port` | der Seite, Vorgabe 8765, immer nur auf 127.0.0.1 |
| `--kamera`, `--liste` | andere Kamera als die angesteckte Webcam; die eingebaute wird nie von selbst genommen |
| `--auswertung` | zeigen, wie lange das Erkennen gedauert hat und woran es lag; braucht weder Kamera noch Server |
| `--kein-browser` | die Seite nicht selbst öffnen, die Adresse steht in der Ausgabe |

Fenstergrößen, Schwellen und Zeitgrenzen stehen in [`config/serienscan.toml`](../config/serienscan.toml).

Die Seite ist nur vom eigenen Rechner erreichbar und nur mit der Adresse, die das Programm bei diesem Start nennt.
Aufrufe anderer Webseiten weist sie ab.

## Abhängigkeiten und Lizenzen

| Paket | Wofür | Lizenz |
| --- | --- | --- |
| opencv-python | Kamera, Strichcode, Bilder | Apache-2.0; bringt unter anderem FFmpeg (LGPL) mit |
| zxing-cpp | Strichcode | Apache-2.0 |
| rapidocr-onnxruntime | gedruckte ISBN; Modelle aus PaddleOCR | Apache-2.0 |
| openvino, openvino-telemetry | rechnet die Modelle; Telemetrie abgeschaltet | Apache-2.0 |
| onnxruntime | rechnet die Modelle, wenn OpenVINO nicht geht | MIT |
| numpy | Bilddaten | BSD-3-Clause |
| FastAPI, uvicorn | die Seite | MIT, BSD-3-Clause |

## Tests

```sh
uv run --directory serienscan pytest 2>&1 | cat
```

Ohne Kamera, Netz und Dienste: Die Bilder sind gezeichnet, Server und Kataloge nachgestellt, und was der Server
bekommt und antwortet, wird gegen den Vertrag geprüft.
