# Android-Apps

Bisher gibt es die Erfassungs-App. Sie hält sich an den Vertrag in `contracts/` und kennt den Server nur darüber.

| Ordner | Inhalt |
|---|---|
| `erfassung/` | die App: Warteschlange, Abgleich, Oberfläche |
| `gemeinsam/api/` | Zugriff auf die API nach Vertrag, reines Kotlin |
| `gemeinsam/kamera/` | Kamera, Barcode, Bildaufbereitung ohne Ortsdaten |
| `gemeinsam/gestaltung/` | Farben und das Band mit der Sammlung |

## Stand der ersten Version

Fotografiert wird von Hand, je Foto ein Tipp. Ein ganzer Kasten geht von oben nach unten, Boden für Boden, auf jedem Foto nur ein Boden. „Nächster Boden“ sagt, dass das nächste Foto tiefer liegt, und lässt sich zurücknehmen, solange dazu noch kein Foto da ist. Selbstauslösen beim Abfahren eines Kastens, Führung am Handy mit Lückenwarnung und die Buch-Automatik aus `docs/konzept.md` fehlen noch. Gebaut wird nur ein Debug-Paket; mit echter Kamera, HTTPS und dem Schlüsselspeicher eines Handys ist die App noch nicht erprobt.

## Voraussetzungen

Java 17 und das Android-SDK mit Plattform 36. `ANDROID_HOME` zeigt darauf, oder `local.properties` enthält `sdk.dir`.

Gradle bringt der Wrapper mit, derzeit 9.5.1. Die Version ist nach beiden Seiten begrenzt: VS Code startet Gradle mit
seinem eigenen Java 25, das geht erst ab Gradle 9.1. Das Android-Plugin 8.13 läuft nicht mit Gradle 9.6 oder neuer. Wer
die Version ändert, ändert in `gradle/wrapper/gradle-wrapper.properties` auch die Prüfsumme mit.

Alle Befehle laufen in `apps/`.

## Testen

```bash
./gradlew :gemeinsam:api:test :gemeinsam:kamera:testDebugUnitTest :erfassung:testDebugUnitTest
```

Die Tests brauchen kein Gerät und kein Netz außer beim ersten Laden der Bibliotheken. Sie prüfen auch, dass die Beispiele aus `contracts/` lesbar sind und die erzeugten Körper die Schemas bestehen.

## Bauen und installieren

```bash
./gradlew :erfassung:assembleDebug
adb install -r erfassung/build/outputs/apk/debug/erfassung-debug.apk
```

## Verbinden

Die App braucht beim ersten Mal eine Verbindung zum Server, sie holt dort die Sammlung. Adresse und Geräteschlüssel kommen vom Server; wie man ihn startet und einen Schlüssel erzeugt, steht in [`server/README.md`](../server/README.md).

- **Über USB:** `adb reverse tcp:8000 tcp:8000`, in der App `http://127.0.0.1:8000`. Unverschlüsselt geht nur dieser Weg.
- **Im WLAN:** nur `https://` mit einem Zertifikat, dem Android vertraut. Selbst installierten Zertifikaten vertraut die App nicht.

Der Schlüssel liegt verschlüsselt am Handy und gilt nur für die eingestellte Adresse. Eine andere Adresse löscht ihn.

`127.0.0.1` gehört allen Apps am Handy: Eine andere App könnte sich dort als Server ausgeben, solange das Kabel nicht verbunden ist. Bei Verdacht den Schlüssel am Server sperren und einen neuen eintragen.

## Was der Posteingang fragt und was aus den Listen fehlt

Steht bei einem Verkaufsvorschlag „Titel eintragen“ oder „Von Hand prüfen“, fragt der Posteingang danach: Titel eingeben oder entscheiden. Eine Freigabe unterwegs zeigt die App, bis sich am Buch etwas ändert; ein neues Regalfoto erkennt erst der Server. Ein Buch mit einem abgeschlossenen Nachfoto fehlt in Paketen, ISBN-Listen und Vorschlägen, bis der Rechner das Foto verarbeitet hat. Ein Nachfoto, das der Server nicht annimmt, blendet nichts aus, außer das Buch ist darin als besonders vorgemerkt.

## Umgestellte Bücher

Gilt ein Buch als umgestellt, zeigt die Buchseite den alten und den neuen Platz, die Rückenbilder, soweit vorhanden, und das Ergebnis des Vergleichs; in Listen steht „Umgestellt von …“. Im Posteingang steht es nur, wenn die Rücken nicht sicher zusammenpassen. „Doch zwei Bücher“ gibt es an beiden Stellen. Ist offen, welches Buch gesehen wurde, fragt der Posteingang nach: eines der möglichen oder keines davon. Beides geht ohne Verbindung und wird später gesendet. Weil sich zwei Bücher nicht wieder zusammenlegen lassen, fragt die App vor „Doch zwei Bücher“ und vor „Keines davon“ noch einmal. Ist das Buch seither weitergewandert, steht unter „Vorher“ und „Nachher“ auch, wo es jetzt ist. Was dabei gilt, steht in [`contracts/README.md`](../contracts/README.md) unter „Umgestellt oder doppelt“.

Welcher Rücken an einer Vormerkung im Foto steht, weiß erst der Server. Bis er gerechnet hat, sperrt das Handy deshalb eher zu viel: die ganze Aufnahme, alle Bücher, die auf dem fotografierten Boden stehen oder vor einer eigenen Eingabe dort standen, und die möglichen Bücher einer offenen Frage zu diesem Boden. Wer keinen Boden hat, zählt zu jedem Boden seines Kastens; ein Foto ohne Boden gilt für den ganzen Kasten. Ein Nachfoto zeigt nur sein Buch und sperrt keine Nachbarn.

## Mögliche Ausgaben

Stehen bei einem Buch mehrere Ausgaben zur Wahl, zeigt die Buchseite je Ausgabe Jahr, Verlag und ISBN und dazu nur, worin sie sich unterscheiden: Einband, Seitenzahl, Höhe, Auflage, notfalls Titel, Autor, Sprache und Quelle. Fehlt eine Angabe, steht dort nichts. Nennt der Katalog mehr Treffer, als abgerufen oder gezeigt wurden, sagt die App, dass die eigene Ausgabe fehlen kann, außer eine davon hat die gescannte ISBN. Bei nur einer Ausgabe zeigt die Karte alles, was der Katalog nennt.

## Was am Handy bleibt

Jede Aufnahme liegt in einer Warteschlange, bis der Server sie bestätigt hat. Sie übersteht Netzausfall und Neustart. Deinstallieren löscht auch das noch nicht Gesendete.

Nach der Bestätigung geht das Originalfoto. Am Handy bleiben eine verkleinerte Vorschau je Foto (zum Antippen beim Vormerken), die vom Server geholten Buchrücken und die letzten Rückmeldungen. Sie liegen im privaten Speicher der App und werden nicht in die Cloud gesichert. Was ein Abbruch verwaist liegen ließ, räumt die App beim nächsten Start weg.

Bis ein Foto eingetragen ist, liegt es im privaten Speicher so, wie die Kamera es geliefert hat, samt Metadaten; hochgeladen wird nur die bereinigte Fassung. Lässt sich ein Foto auch nach einigen Versuchen nicht lesen, zeigt es die Warteschlange. Es bleibt, bis du es verwirfst. Ist beim Öffnen von „Einzelnes Buch“ noch ein Buch offen, fragt die App, ob es weitergeht oder ein neues beginnt; das offene lässt sich auch in der Warteschlange fertigstellen. Jedes Foto merkt sich beim Auslösen, zu welcher Aufnahme es gehört: Wird es erst später eingetragen, landet es in keiner anderen. Gibt es von derselben Buchseite schon ein neueres Foto, fällt das ältere weg, als wäre es gleich ersetzt worden.

Die Schwellen für die Hinweise „unscharf“ und „dunkel“, der Takt des Abgleichs und die Kanten, bis zu denen die kleinen Vorschauen und die Fotos in voller Ansicht geladen werden, stehen in `config/erfassung-app.json`. Sie werden beim Bauen übernommen.
