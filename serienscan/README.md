# Serien-Scan

Ein Buch nach dem anderen vor die Webcam halten, ohne dazwischen etwas anzutippen. Das Programm liest den
Strichcode oder die gedruckte ISBN, ordnet sie dem schon erfassten Buch im Kasten zu und meldet das an den Server.
Läuft unter Linux; mit dem [Server](../server/README.md) spricht es nur über den [Vertrag](../contracts/README.md).

## Starten

1. Der Server läuft ([server/README.md](../server/README.md)).
2. Einmal je Sammlung einen eigenen Geräteschlüssel erzeugen. Er bestimmt die Sammlung.

   ```sh
   uv run --project server kolophon-server schluessel-erzeugen <sammlung> --name "Serienscan"
   mkdir -p ~/.config/kolophon
   touch ~/.config/kolophon/serienscan.token
   chmod 600 ~/.config/kolophon/serienscan.token
   ```

   Die Datei in einem Editor öffnen und den Schlüssel hineinschreiben, sonst nichts. Nie auf der Befehlszeile
   eingeben: Er bliebe in ihrem Verlauf.
3. Im Haupt-Ordner:

   ```sh
   uv run --project serienscan kolophon-serienscan
   ```

   Die Seite öffnet sich im Browser. Beenden mit Strg+C.

## Scannen

1. **Kasten antippen.** Ab hier ist nichts mehr zu tun als Bücher hinzuhalten.
2. **Buch vor die Kamera:** am besten ins Kernfenster („am besten hier“), der größere Rahmen geht auch. Rund 15 cm
   Abstand, still halten. Die Töne:

   | Ton | Bedeutet |
   | --- | --- |
   | ein hoher | gescannt |
   | zwei tiefe, raue | Zweifel, Frage am Schluss |
   | zwei kurze mittlere | schon gescannt oder steht schon bei den Zweifeln |

   Passt keine ISBN im Kasten, fragt das Programm die Kataloge nach Titel und Autor. Der Ton kommt dann ein paar
   Sekunden später, das nächste Buch kann sofort davor.
3. **Fertig** gibt die Kamera frei. Jetzt stehen da:
   - die **Zweifel**: das richtige Rückenbild antippen, „Neues Buch“ oder „Verwerfen“,
   - die Bücher **noch ohne Scan** mit Rückenbild, Boden und Platz. Hat ein Buch keine lesbare ISBN, lässt sich hier
     die Ausgabe wählen. Als gescannt gilt es damit nicht und kommt in keine ISBN-Liste.

„Spiegeln“ dreht nur die Anzeige. Die Schärfe wird beim ersten Buch einmal eingestellt und gemerkt; „Neu
scharfstellen“ sucht noch einmal. Verlangt der Browser noch einen Klick für den Ton, steht oben „Ton einschalten“.

Werden neue Fotos erst während des Scannens verarbeitet, holt „Anderer Kasten“ den Bestand neu.

## Wie zugeordnet wird

Die Regel steht in [`core/serienscan.py`](../core/src/kolophon_core/serienscan.py), damit das Handy dieselbe
verwenden kann. Der Reihe nach: die geltende ISBN, die möglichen Ausgaben, Titel und Autor laut Katalog. Von selbst
zugeordnet wird nur, wenn genau ein Buch ohne Scan passt; über den Titel nur, wenn auf beiden Seiten ein Autor
bekannt ist. Dieselbe ISBN noch einmal ändert nichts. Passt dann noch ein zweites Buch ohne Scan, wird am Schluss
gefragt.

## Was gespeichert wird

Kein Kamerabild. Unter `data/serienscan/` (von Git ausgeschlossen, nur für dich lesbar):

| Ort | Inhalt |
| --- | --- |
| `offen/` | je Scan oder Zweifel eine Datei, sofort beim Lesen geschrieben |
| `gesendet/` | vom Server angenommen, aber in seinem Bestand noch nicht zu sehen |
| `abgelehnt/` | endgültig abgelehnt, mit der Meldung |
| `geraet` | Kennung dieses Rechners; der Server bindet den Geräteschlüssel an sie |
| `einstellungen.json` | Schärfe, Spiegelung, letzter Kasten |

Nach einem Abbruch macht ein neuer Start dort weiter. Ist der Server nicht erreichbar, wartet alles und geht später
hinaus. Wer den Ordner löscht, verliert Wartendes und braucht einen neuen Geräteschlüssel.

Das Lesen läuft am eigenen Rechner. Ins Netz geht nur die ISBN an die Kataloge aus
[`config/kataloge.toml`](../config/kataloge.toml), ohne Angaben zu dir oder zum Bestand.

## Optionen

| Option | Bedeutung |
| --- | --- |
| `--server` | Vorgabe `http://127.0.0.1:8000`; ein anderer Rechner nur mit `https` |
| `--schluesseldatei` | Vorgabe `~/.config/kolophon/serienscan.token`; statt der Datei geht `KOLOPHON_GERAETESCHLUESSEL` |
| `--daten` | Vorgabe `data/serienscan` im Repository |
| `--port` | der Seite, Vorgabe 8765, immer nur auf 127.0.0.1 |
| `--kamera`, `--liste` | andere Kamera als die angesteckte Webcam; die eingebaute wird nie von selbst genommen |
| `--kein-browser` | die Seite nicht selbst öffnen, die Adresse steht in der Ausgabe |

Fenstergrößen, Schwellen und Zeitgrenzen stehen in [`config/serienscan.toml`](../config/serienscan.toml).

Die Seite ist nur vom eigenen Rechner erreichbar und nur mit der Adresse, die das Programm bei diesem Start nennt.

## Abhängigkeiten und Lizenzen

| Paket | Wofür | Lizenz |
| --- | --- | --- |
| opencv-python | Kamera, Strichcode, Bilder | Apache-2.0; bringt unter anderem FFmpeg (LGPL) mit |
| zxing-cpp | Strichcode | Apache-2.0 |
| rapidocr-onnxruntime | gedruckte ISBN; Modelle aus PaddleOCR | Apache-2.0 |
| onnxruntime | rechnet die Modelle | MIT |
| numpy | Bilddaten | BSD-3-Clause |
| FastAPI, uvicorn | die Seite | MIT, BSD-3-Clause |

## Tests

```sh
uv run --directory serienscan pytest 2>&1 | cat
```

Ohne Kamera, Netz und Dienste: Die Bilder sind gezeichnet, Server und Kataloge nachgestellt, und was der Server
bekommt und antwortet, wird gegen den Vertrag geprüft.
