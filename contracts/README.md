# Vertrag

Verbindlich für `server/`, `pipeline/`, `core/`, `serienscan/`, `synology/` und `apps/`. Geändert wird hier zuerst (Skill `api-aendern`).

| Ort | Inhalt |
| --- | --- |
| `api/openapi.yaml`, `api/schema.json` | Aufrufe und ihre Körper |
| `gemeinsam.schema.json` | gemeinsame Typen und feste Werte |
| `ereignisse/ereignis.schema.json` | Änderungen aus der App |
| `ki/` | Antworten des Modells, je Datei in sich geschlossen |
| `ablage/` | Dateien zwischen Server und Pipeline |
| `tabellen/` | je Tabelle eine Datei: Schicht, Schlüssel, Spalten |
| `beispiele/` | je Schema gültige und ungültige, alle erfunden |

## Überall

- Kennungen sind UUIDs in Kleinschreibung, Zeiten ISO 8601 in UTC mit `Z`, ISBNs 13-stellig.
- Unbekanntes und Unlesbares ist `null`, Listen sind leer. Nur die KI darf statt `null` auch `""` liefern; die Pipeline macht daraus `null`.
- Texte haben höchstens 500 Zeichen, Widmung und Notiz 2000. Längeres aus Katalogen kürzt die Pipeline, eine längere KI-Antwort ist ungültig.
- Die Muster kommen ohne Lookahead aus, weil auch Go sie liest. Ein Zeilenumbruch am Ende ist trotzdem ungültig; `kolophon_contracts` lehnt ihn ab.
- Anfragen sind geschlossen, Antworten dürfen wachsen. Innerhalb von `v1` wird nur ergänzt; die App ignoriert unbekannte Felder und Werte.

## Sicherheit

- **Geräteschlüssel** (Kopf `X-Kolophon-Geraet`): Der Server erzeugt ihn zufällig mit mindestens 128 Bit, speichert nur seinen Hash und setzt ihn nie gleich `geraet`. Er steht nie in einem Körper, in der Ablage oder im Protokoll.
- **Gerät:** `geraet` erzeugt die App. Der Server bindet es beim ersten Gebrauch an den Schlüssel; weicht es später ab: `geraet_falsch`.
- **Sammlung:** kommt immer aus dem Schlüssel. Fremdes antwortet wie Unbekanntes mit 404. Nennt ein Ereignis eine andere Sammlung: `sammlung_falsch`.
- **Grenzen:** Bytes, Pixel und Zahl der Bilder sowie die Größe eines JSON-Körpers stehen in `config/` und in `info.grenzen`. Der Server bricht schon beim Lesen ab (413). Die `maxLength` und `maxItems` der Schemas sind die äußeren Schranken.
- **Bilder:** Typ aus den ersten Bytes (sonst 415), keine Ortsdaten (422 `ortsdaten_enthalten`), Auslieferung mit `X-Content-Type-Options: nosniff`.
- **Zeit:** Liegt ein Zeitpunkt aus der App mehr als 5 Minuten in der Zukunft, lehnt der Server ab (`zeit_falsch`).
- **Fehler:** immer `{"fehler": {"code", "meldung", "details"}}`, auch wenn das Framework eine andere Form liefert. `meldung` ist ein fester Text ohne Werte aus der Anfrage. Eine Methode, die es zu einem Pfad nicht gibt, ergibt 405 mit `anfrage_ungueltig`.
- **Eingaben:** Werte aus Anfragen, Büchern, Katalogen und KI gehen nur als gebundene Parameter in SQL und nie als Text in einen Pfad; in Dateinamen stehen nur geprüfte Kennungen und Prüfsummen. Ein ungültiges `ab` ergibt 422.
- **Protokoll:** nie Werte oder Köpfe. Ein `ValidationError` enthält die geprüften Daten und gehört deshalb nicht hinein.

## Aufnahme

1. `POST /v1/captures` legt die Aufnahme an. Ein Nachscan eines erfassten Buchs nennt `exemplar` (nur `art: buch`); dann entsteht kein zweites Exemplar.
2. `PUT /v1/captures/{aufnahme}/bilder/{bild}` je Bild, mit `X-Kolophon-SHA256`.
3. `POST /v1/captures/{aufnahme}/abschluss` mit Reihenfolge und Anzahl. Erst dann wird verarbeitet.

Der Abschluss muss nicht jedes gespeicherte Bild nennen. Nicht genannte bleiben gespeichert, stehen aber nicht in der Abschlussdatei und werden nicht verarbeitet; zu `bilder_je_aufnahme` zählen sie mit. Nach dem Abschluss nimmt die Aufnahme kein neues Bild mehr an (409 `konflikt`).

`naechster_boden` (je Bild, freiwillig, sonst `false`): Der Mensch hat vor diesem Bild den nächsten Boden darunter begonnen. Ohne `bewegung` ist dann die Hauptreihe dieses Bilds der Boden unmittelbar unter der Hauptreihe des vorigen Bilds, die übrigen Reihen richten sich danach aus; ohne das Zeichen zeigt ein Bild denselben Boden wie das vorige: Dessen Boden hat die Reihe auf der Höhe der vorigen Hauptreihe, sonst die eigene Hauptreihe. Angeschnitten ist eine Reihe, von der kein Rücken ganz zu sehen ist; sie ist dafür nie der Anhalt, wenn das Foto eine nicht angeschnittene Reihe hat. Hauptreihe ist die mit den meisten nicht angeschnittenen Rücken (der Rahmen berührt weder oben noch unten den Bildrand), bei Gleichstand die höhere. Mit `bewegung` gilt die Bewegung.

Bei `zeit_falsch` behält die App die Aufnahme, zeigt die Ursache und sendet sie später erneut. Zeitpunkte, die der Server noch nicht gespeichert hat, darf sie berichtigen wie bei Ereignissen. Jeder Schritt darf wiederholt werden. Nach einem Abbruch nennt `GET /v1/captures/{aufnahme}` die gespeicherten Bilder.

## Übergabe zwischen Server und Pipeline

Entscheidung 0015. Je Sammlung ein Ordner unter einer Wurzel aus der Konfiguration. Er heißt wie das Schema im Katalog: die Sammlungskennung mit `_` statt `-`.

```
<wurzel>/<schema>/bilder/<sha256>.<jpg|png|webp>    Originale und Ausschnitte
<wurzel>/<schema>/bilder/klein/<sha256>.jpg         Thumbnails, schreibt die Pipeline
<wurzel>/<schema>/bilder/gross/<sha256>.jpg
<wurzel>/<schema>/eingang/<aufnahme>.json           ablage/abschluss, schreibt der Server
<wurzel>/<schema>/ereignisse/<kennung>.json         ablage/ereignis, schreibt der Server
<wurzel>/<schema>/stand.json                        ablage/stand, schreibt die Pipeline
<wurzel>/<schema>/abgelegt/                         was die Pipeline nicht verarbeiten kann
```

- **Vollständig:** Eine sichtbare Datei ist vollständig. Wie, entscheidet der Anschluss an den Speicher.
- **Lauf:** Der Server stößt nach einem Abschluss und nach angenommenen Ereignissen einen Lauf an. Läuft schon einer, folgt genau ein weiterer. Je Sammlung höchstens ein Lauf zugleich; die Pipeline stellt das selbst sicher, in Databricks der Job. Einen schnellen Weg an der Pipeline vorbei gibt es in Phase 1 nicht; Ausnahme ist der Regalplan, den der Server selbst aus den angenommenen Ereignissen rechnet („Regalplan“).
- **Fehlerhaftes:** Eine nicht verarbeitbare Datei verschiebt die Pipeline nach `abgelegt/` und läuft weiter. Sonst verschiebt und ändert sie in `eingang/` und `ereignisse/` nichts. Bei einer abgelegten Aufnahme meldet sie jedes ihrer Bilder als `foto` mit `fehlgeschlagen` und vermerkt, wenn die Abschlussdatei selbst unbrauchbar ist, in `abgelegt/aufnahme-<aufnahme>.json`, seit wann sie abgelegt ist. Eine Aufnahme, der ein Bild fehlt, ist nicht fehlerhaft: Sie wartet und bleibt liegen.
- **Zurück:** Der Server liest nur die Schichten `technik` und `gold_verkauf` und `stand.json`. `daten` in `rueckmeldungen` und `aenderungen` ist das `daten` der Antwort.
- **Stand:** Die Pipeline schreibt `stand.json` beim Anlegen der Sammlung, nach dem ersten Lauf, nach jedem Lauf mit Änderungen und wenn die Nummern nicht zu den Tabellen passen, immer zuletzt. `stand` ist `null`, solange nie ein Lauf war. `info` und die `stand`-Felder der Antworten kommen daraus; fehlt die Datei: 503. `results` und `changes` liefern nur Nummern bis `letzte_…`. `datenbestand` entsteht mit der Datei und bleibt. Ist `letzte_…` kleiner als das `since` der App, beginnt sie bei 0.

`stand` in `stand.json` ist der Beginn des letzten Laufs mit Änderungen, gemessen bevor er `ereignisse/` liest. Auch ein Lauf, der nur Ereignisse verarbeitet, zählt dazu. Die App zeigt eigene angenommene Eingaben über dem Stand des Servers, bis `info.stand` jünger ist als ihre Annahme (Kopf `Date`). Das ist nur Anzeige; Sperre und Listen hält der Server.

## Pipeline: wiederholbar

- **Nummern** vergibt nur die Pipeline, und nur, wenn sich `daten` oder `geloescht` vom letzten Eintrag gleicher `art` und `kennung` unterscheiden.
- **Zeiten** in Silber und Gold stammen aus den Eingaben (Abschluss oder Ereignis), nie aus der Uhr.
- **Funde und Lesungen:** `buchruecken` hält nur den Fund. Lesungen stehen allein in `ki_antworten`, gefunden über Prüfsumme, Modell, Prompt-Version und Versuch. Nur eine gültige zählt; ein Fehlschlag sperrt keinen neuen Versuch.
- **Exemplare bleiben:** Ein neuer Fund gehört zu dem Exemplar, dessen früherer Fund im selben Bild sich am stärksten mit ihm überlappt, ab der Schwelle aus `config/`; je Bild und Finde-Antwort (`ki_antwort_finden`) höchstens ein Fund je Exemplar. Die Antworten werden in der Reihenfolge von `gefunden` zugeordnet, bei Gleichstand nach Kennung. Erst sonst wird zwischen Bildern zusammengeführt, gesucht („Foto am Regal“) oder neu angelegt. Die Kennung folgt aus dem ältesten Fund, ohne Fund (Buchaufnahme, ISBN-Scan mit Standort) aus Aufnahme oder Ereignis. Ein neuer Prompt entfernt kein Exemplar.
- **Aufnahmen** stehen erst in `aufnahmen`, wenn alle Bilder da sind und ihre Prüfsummen stimmen.
- **Gedrehte Lesung:** Bleibt die erste Lesung eines Rückens leer, wird er um 180° gedreht noch einmal gelesen. Die `eingabe` dieser Lesung ist die Prüfsumme (SHA-256) aus der Prüfsumme des Ausschnitts und dem Zusatz `gewendet`, unabhängig davon, wie das gedrehte Bild gerechnet wird.
- **Einordnung:** Die `eingabe` von `buch_einordnen` besteht aus zwei halben Prüfsummen (je 32 Zeichen von SHA-256): die erste nennt nur das Exemplar (`exemplar:<kennung>`), die zweite folgt aus dem gefragten Text und der Prüfsumme des Rückenbilds. An dieser Form hängt, dass gespeicherte Antworten wiedergefunden werden.
- **Scan am Regal** (`isbn_gescannt` mit `standort`, ohne `exemplar`): Gesucht wird erst am genannten Platz, dann in der ganzen Wohnung laut Regalplan. Was „gleiches Buch“ heißt und wie entschieden wird, steht unter „Umgestellt oder doppelt“. Der Reihe nach:
  1. **Am Platz nach ISBN:** ein Exemplar ohne gültigen Scan, dessen geltende ISBN die gescannte ist. Geltend heißt: mit bestätigter Ausgabe, Korrekturen und geändertem Standort; verglichen werden der Kasten, dazu Raum, Boden, Reihe und Position, soweit genannt. Bei mehreren das erste nach Reihe, Position, Kennung.
  2. **Warten:** Findet sich dort keines, bleibt der Scan offen, solange in der Wohnung eine Aufnahme wartet, die Katalogabfrage zur gescannten ISBN aussteht oder bei einem Buch dort ohne Scan eine Abfrage oder Wahl.
  3. **Am Platz nach Titel, Autor und Band**, unter den Exemplaren ohne gültigen Scan: genau eines ist es, bei mehreren wird gefragt.
  4. **Schon gescannt am Platz:** Hat dort ein Buch mit dieser ISBN schon seinen Scan, steht ein weiteres Exemplar daneben; anderswo wird nicht gesucht.
  5. **In der Wohnung:** gleiches Buch, auch eines mit Scan.
  6. Sonst legt er ein Exemplar an (zu vorgemerkten Büchern: „Zweites Exemplar“ unter „Besondere Bücher und Sperre“).

  Eine getroffene Zuordnung steht in `korrekturen` (`feld: isbn_gescannt`) und bleibt.
- **Foto am Regal** (Fund einer Kasten- oder Regalaufnahme, ebenso eine Einzelaufnahme ohne `exemplar`):
  1. **Am Platz nach der Lage,** wie unter „Exemplare bleiben“. Zwischen zwei Durchgängen gilt das nur für Bücher, die jetzt an diesem Platz stehen, und die Lage allein genügt nicht: Widersprechen sich Titel oder Band der beiden Lesungen, sind es zwei Bücher.
  2. **Am Platz nach dem Buch:** Was so keines findet, sucht unter den übrigen Exemplaren am Platz ein gleiches, auch eines ohne Rückenbild, etwa nur gescannt. Welche dieselbe Aufnahme schon nach der Lage gefunden hat, kommen nicht in Frage. Bei mehreren wird entschieden wie unter „Lagen“.
  3. **In der Wohnung:** gleiches Buch.
  4. Sonst bleibt es ein eigenes Exemplar.

## Ereignisse

Jedes hat `kennung`, `geraet`, `zeitpunkt`, `sammlung`, `art`, `daten`.

| `art` | `daten` |
| --- | --- |
| `ausgabe_bestaetigt` | `exemplar`, `ausgabe` |
| `angabe_korrigiert` | `exemplar`, `feld`, `wert` |
| `isbn_gescannt` | `isbn`, dazu `exemplar` oder `standort` |
| `freigegeben` | `kasten`, `boden`, `exemplare` mit je `exemplar`, `ausgabe` |
| `vorgemerkt` | `exemplar` oder `bild` mit `punkt`, dazu `art_des_werts`, `grund` |
| `entscheidung_besonders` | `exemplar`, `entscheidung`, `arten`, `notiz` |
| `status_geaendert` | `exemplar`, `status` |
| `standort_geaendert` | `exemplar`, `standort` |
| `ankauf_gemeldet` | `exemplar`, `angenommen` |
| `paket_zugeordnet` | `exemplar`, `paket` |
| `regal_beschrieben` | `regal`, `wohnung`, `zimmer`, `name`, `kaesten` („Regalplan“) |
| `regal_entfernt` | `regal` |
| `doch_zwei_buecher` | `umstellung` („Umgestellt oder doppelt“) |
| `umstellung_geklaert` | `frage`, `gemeint` („Umgestellt oder doppelt“) |

- **Jüngste gewinnt:** je Angabe die jüngste eines Menschen nach `zeitpunkt`, bei Gleichstand die größere Kennung. `ausgabe_bestaetigt` setzt alle Angaben der Ausgabe zu seinem Zeitpunkt; eine jüngere Korrektur gilt darüber.
- **Korrektur:** Sie gilt je Exemplar. Die Pipeline leitet dafür eine eigene Ausgabe mit `quelle: hand` ab; andere Exemplare bleiben unberührt. Nennt die Korrektur Titel oder Autor und ist keine Ausgabe bestätigt, übernimmt die Ausgabe `hand` nichts aus der gewählten, auch nicht ISBN, Verlag und Jahr; außer deren ISBN ist die gescannte. Die gescannte ISBN bleibt stehen, außer ein Mensch nennt selbst eine ISBN: Dann steht diese in der Ausgabe `hand`. `isbn` auf `null` heißt: Das Buch hat keine.
- **Freigabe:** Mit `ausgabe` wirkt sie wie `ausgabe_bestaetigt` (eine Zeile in `korrekturen`, `feld: ausgabe`). Mit `null` heißt sie nur „gesehen“: Sie erzeugt keine Korrektur, bestätigt keine Angaben, und die Vorschläge bleiben.
- **Offene Ziele** sind kein Fehler: Der Server nimmt an, die Pipeline bewahrt das Ereignis auf und wendet es bei jedem Lauf neu an.
- **Ablehnung:** Nur ein endgültiger Grund nimmt das Ereignis aus der Warteschlange der App: `schema`, `inhalt_abweichend` (Kennung schon mit anderem Inhalt), `zweck_falsch`, `vorgemerkt`, `isbn_ungueltig`, `plan_widerspruechlich` („Regalplan“). Bei `zeit_falsch`, `geraet_falsch` und `sammlung_falsch` behält sie es, zeigt die Ursache und sendet es später erneut. Stimmt die Uhr des Geräts wieder, darf die App bei `zeit_falsch` den Zeitpunkt neu setzen; die Kennung bleibt, denn der Server hat nichts gespeichert. Dazu zieht sie von allen Zeitpunkten, die mit der falschen Uhr entstanden sind, dieselbe Abweichung ab. So bleibt die Reihenfolge der Eingaben erhalten, und eine alte Entscheidung überholt keine jüngere.

## Regalplan

Der Plan sagt, welche Kästen zu welchem Regal gehören und in welchem Zimmer welcher Wohnung es steht
([Entscheidung 0018](../docs/entscheidungen/0018-regalplan-neben-dem-standort.md)). Der Standort eines Buchs bleibt,
wie er ist: Sein `kasten` und `boden` verweisen in den Plan.

- **Ein Ereignis, ein ganzes Regal:** `regal_beschrieben` nennt alles neu, was zum Regal gehört. Die App vergibt
  `regal` als UUID. `regal_entfernt` nimmt nur das Regal aus dem Plan; Bücher, Standorte und Kennungen bleiben.
- **Jüngstes gilt:** je `regal` das jüngste der beiden Ereignisse nach `zeitpunkt`, bei Gleichstand die größere
  Kennung. Eine jüngere Beschreibung holt ein entferntes Regal zurück.
- **Kasten:** `kasten` ist die Kennung in der Sammlung, `buchstabe` der Name im Regal. `spalte` zählt von links ab 1,
  `ebene` von unten ab 1: Was daraufsteht, ist ein eigener Kasten in der nächsten Ebene. `aufsatz` sagt, dass der
  Kasten einen Aufsatz hat; dessen Fächer stehen in `faecher`.
- **Fächer:** von oben nach unten, `boden` wie im Standort. `OBEN` ist, was obenauf steht.
- **Widerspruch** (`plan_widerspruechlich`): im selben Regal zwei Kästen mit gleicher Kennung, gleichem Buchstaben
  oder am selben Platz (`spalte`, `ebene`), im selben Kasten zwei Fächer mit gleichem `boden`, oder `OBEN` nicht an
  erster Stelle.
- **Höchstens ein Regal je Kasten:** Nennen die geltenden Beschreibungen mehrerer Regale denselben `kasten`, steht er
  im Regal mit der jüngsten und fehlt in den anderen. Gibt das jüngere Regal den Kasten frei, gilt wieder die jüngste
  übrige Beschreibung, die ihn nennt. Zum Umstellen genügt damit ein Ereignis für das neue Regal, und die Reihenfolge
  des Eintreffens ist gleich. Der Server lehnt deswegen nichts ab.
- **Lesen:** `GET /v1/shelves` nennt die geltenden `regale` und unter `vergeben` jede je beschriebene Kastenkennung mit
  allen je genannten Böden, auch aus überholten Beschreibungen und entfernten Regalen. `info.faehigkeiten` nennt dafür
  `shelves`. Ein Backend, das die Ereignisse selbst auswertet, zeigt den Plan sofort nach der Annahme, ohne Pipeline
  und auch in einer leeren Sammlung.
- **Neue Kennungen** (Regel für Clients, der Server erzwingt sie nicht): Eine Kastenkennung ist je Sammlung eindeutig,
  auch über mehrere Wohnungen. Ein neuer Kasten bekommt eine Kennung, ein neues Fach in seinem Kasten einen `boden`,
  der weder in `vergeben` noch in den Standorten von Büchern (`changes`) noch in eigenen wartenden Eingaben vorkommt.
  Einen bekannten Kasten wieder zu verwenden ist erlaubt, beim Umstellen oder wenn ein entferntes Regal neu entsteht;
  `OBEN` heißt immer so.
- **Pipeline:** Sie bewahrt die Ereignisse auf wie alle anderen und ändert daraus an keinem Buch etwas.
- **`boden` und Plan:** Sie stimmen überein, wenn der `boden` vom Etikett oder aus der Eingabe kommt. Bei
  Kastenaufnahmen ohne Etikett nummeriert die Pipeline bisher nur Reihen mit Büchern und kennt `OBEN` nicht: Leere
  Fächer und Bücher obenauf verschieben dort die Nummern.

## Umgestellt oder doppelt

Taucht ein Buch in derselben Wohnung an einem anderen Platz auf, als im Bestand steht, gilt es als **umgestellt**, nicht
als zweites Exemplar (Konzept, „Umgestellt oder doppelt“). Das gilt für Fotos und Scans in jeder Sammlung.

### Begriffe

- **Sichtung:** Ein Buch wurde an einem Platz gesehen: ein Fund auf einem Regalfoto oder eine Einzelaufnahme (Zeit:
  `abgeschlossen`) oder ein `isbn_gescannt` mit `standort` (Zeit: `zeitpunkt`). Es zählt die Zeit des Geräts, nie die
  des Eintreffens.
- **Platz:** Kasten und Boden. Ein fehlender Boden widerspricht keinem; Reihe und Position zählen nicht.
- **Alter Platz:** jeder, von dem das Buch umgestellt wurde, seit zuletzt ein Mensch seinen Standort genannt hat
  (`standort_geaendert`, beantwortete Frage).
- **Bestätigt** ist ein Umstellen, sobald der alte Platz danach einmal ohne das Buch fotografiert wurde: eine fertig
  verarbeitete Regalaufnahme dieses Fachs, abgeschlossen nach der ersten Sichtung am neuen Platz, in der es nicht
  vorkommt und in der an seiner Stelle weder ein unlesbarer Rücken noch eine gemeldete Lücke ist (ist die Stelle unbekannt: im
  ganzen Fach).
  War kein Boden bekannt, zählt nur eine Aufnahme des ganzen Kastens. Ein fehlgeschlagenes oder unfertiges Foto
  bestätigt nichts.
- **Danach noch zeigen:** Ein alter Platz zeigt das Buch noch, wenn ein Fund auf einem Regalfoto dort nach ISBN oder
  Titel und Rücken dieses Buch meint, jünger ist als die erste Sichtung am neuen Platz und das Umstellen bis dahin nicht
  bestätigt war.
- **Zurückgestellt:** Zeigt der alte Platz das Buch nach der Bestätigung wieder, ist es erneut umgestellt, mit
  Rückenvergleich und Hinweis wie sonst.
- **Wohnung:** die `wohnung` des Regals, in dem der Kasten laut geltendem Plan steht. Derselbe Kasten ist immer dieselbe
  Wohnung. Steht von zweien einer in keinem Regal, gilt es nur dann als dieselbe, wenn der Plan der Sammlung höchstens
  eine Wohnung nennt, sonst ist sie unbekannt. Eine Sammlung ohne Regalplan nennt keine: Alle ihre Kästen sind eine
  Wohnung. Zwischen zwei verschiedenen Wohnungen ist nie etwas umgestellt.
- **Gleiches Buch:** dieselbe geltende ISBN. Hat keines in Frage Kommende diese ISBN, gleicher Titel, Autor und Band,
  verglichen wie unter „Zweites Exemplar“ (Titel und Autor); nennen beide einen Band und verschiedene, sind es zwei.
  Über den Titel nie ein Buch, dessen gescannte oder von einem Menschen bestimmte ISBN eine andere ist. Unlesbares
  passt zu nichts.
- **Durchgang:** Regalaufnahmen (`kasten`, `regalfoto`; von `begonnen` bis `abgeschlossen`) einer Sammlung, zwischen
  denen nie länger als die Pause liegt, ein Wert in `config/`.
- **Zwei zugleich** belegen nur Fotos: zwei Funde in Aufnahmen desselben Durchgangs an zwei Plätzen. Ein Scan und eine
  Einzelaufnahme zählen dafür nie, das Buch ist dabei in der Hand. Ein Scan an einem anderen Platz heißt also
  umgestellt, auch kurz nach dem Foto und auch zurück an einen alten Platz.
- **Rückenvergleich** (`ki/ruecken_vergleichen`): nur für Paare, die nach ISBN oder Titel schon passen, der ältere
  Rücken zuerst. `gleich` heißt passt, `verschieden` heißt eigenes Buch, `unklar` heißt unklar, ebenso jedes Urteil
  unter der Schwelle aus `config/`. Fehlt an einem Platz das Rückenbild, wird nicht gefragt (`bild_fehlt`). Solange die
  Antwort aussteht, ist nichts entschieden; kommt nie eine brauchbare, gilt `unklar`.

### Lagen

| Lage | Ergebnis | `vergleich` |
| --- | --- | --- |
| Rücken passen zusammen | umgestellt | `passt` |
| Vergleich unklar | umgestellt, Hinweis im Posteingang | `unklar` |
| ein Rückenbild fehlt, etwa beim Scan | umgestellt, Hinweis im Posteingang | `bild_fehlt` |
| Rücken deutlich verschieden | eigenes Buch | – |
| Scan an einem anderen Platz, auch kurz nach dem Foto | umgestellt, Hinweis im Posteingang | `bild_fehlt` |
| im selben Durchgang zwei Funde an zwei Plätzen | zwei Exemplare | – |
| ein Regalfoto des alten Platzes zeigt das Buch noch, Umstellen nicht bestätigt | zwei Exemplare | – |
| der alte Platz zeigt es wieder, nachdem er ohne es fotografiert war (zurückgestellt) | umgestellt | wie oben |
| mehrere passen gleich gut | Frage (`mehrere_passen`) | – |
| nicht sicher dieselbe Wohnung | Frage (`wohnung_unbekannt`) | – |
| andere Wohnung | eigenes Buch | – |
| das Buch hatte im selben Kasten noch keinen Boden | es bekommt ihn, kein Hinweis | – |

Entschieden wird über eine Sichtung, die am Platz nichts gefunden hat, in dieser Reihenfolge:

1. In Frage kommen die gleichen Bücher aus derselben oder einer unbekannten Wohnung.
2. Weg fällt, wessen Rücken deutlich verschieden ist, und bei einem Fund auf einem Regalfoto, wer im selben Durchgang
   mit einem Fund an einem anderen Platz steht.
3. Bleiben welche aus derselben Wohnung, zählen nur sie; unter ihnen nur die, deren Rücken passen, wenn es solche gibt.
4. Keines: eigenes Buch. Genau eines aus derselben Wohnung: umgestellt. Sonst Frage.

Der Standort eines Buchs ist der der jüngsten Sichtung oder Eingabe (Zeit, dann Kennung); der alte bleibt im Verlauf.
Nennt sie im selben Kasten keinen Boden, keine Reihe oder Position, bleibt die bisherige Angabe. Dasselbe Buch bleibt
dasselbe Exemplar: Scan, bestätigte Ausgabe, Korrekturen, Vormerkung und Status gehen mit.

**Genanntes Buch:** Ein Nachfoto (Aufnahme mit `exemplar`) und ein `isbn_gescannt` mit `exemplar` und `standort` nennen
ihr Buch; gesucht wird nicht. Liegt der Platz anderswo, ist es umgestellt und trägt den Hinweis; `verschieden` zählt
hier als `unklar`. Wer sendet, nennt nur ein Buch derselben Wohnung und lässt bei Zweifeln einen Menschen wählen. Ohne
`standort` ändert ein Scan wie bisher keinen Platz.

### Hinweis

Die Rückmeldung `buch` trägt `umgestellt`, wenn das Programm das Buch umgestellt hat:

- `umstellung` (Kennung), `von`, `nach`, `vergleich`, `ruecken_bild_vorher`, `ruecken_bild_nachher` (je `null`, wenn es
  keines gibt). Bei `unklar` und `bild_fehlt` zeigt die App es im Posteingang, bei `passt` nur beim Buch.
- Er nennt das jüngste Umstellen. Er entfällt, wenn danach ein Mensch den Standort nennt (`standort_geaendert`, auch
  den alten) oder wenn getrennt wird. Nach einer beantworteten Frage gibt es keinen.
- Alte Apps zeigen weder Hinweis noch Frage: Das Buch steht am neuen Platz, ein Scan mit offener Frage wartet.
- Eine gemeldete `umstellung` behält ihre Kennung, auch wenn später ältere Sichtungen eintreffen.

### Frage

Die Rückmeldung `umstellfrage` nennt den neuen Platz, das Buch dort und die `kandidaten`, in Regalfolge.

- **Foto:** Der Fund ist vorerst ein eigenes Exemplar (`exemplar`). Ist ein Kandidat gesperrt, ist auch dieses
  gesperrt („Zweites Exemplar“, auch ohne ISBN und Scan).
- **Scan:** `exemplar` ist `null`, der Scan bleibt offen.
- **Antwort** ist `umstellung_geklaert` mit `frage` (Kennung der Rückmeldung) und `gemeint`; die jüngste gilt.
  Nennt `gemeint` einen Kandidaten, gehört die Sichtung zu ihm, und er steht jetzt dort. Das vorläufige Exemplar
  entfällt (`geloescht`), seine Eingaben gehen an den Kandidaten, außer `doch_verkaufen`: Im Zweifel bleibt gesperrt.
  Mit `null` bleibt es ein eigenes Buch, beim Scan legt es die Pipeline jetzt an. Ein anderes `gemeint` wirkt nicht.
  Nach einer wirksamen Antwort entfällt die Rückmeldung.
- Eine Frage beantwortet sich nie selbst. Wer nicht mehr in Frage kommt, fällt aus den Kandidaten; bleibt keiner,
  entfällt sie, und das Buch bleibt ein eigenes.

### Doch zwei Bücher

`doch_zwei_buecher` mit der `umstellung` aus dem Hinweis trennt an diesem Umstellen, auch wenn das Buch inzwischen
weitergewandert ist: Spätere Plätze gehören dann dem abgetrennten. Genauso trennt das Programm selbst, wenn ein alter
Platz das Buch danach noch zeigt oder zwei Funde desselben Durchgangs an zwei Plätzen stehen. Solange eine früher
abgeschlossene Aufnahme des alten Fachs noch wartet, trennt es nicht wegen des alten Platzes: Bis dahin gilt das Buch
als zurückgestellt.

- Das **alte Exemplar** behält seine Kennung und steht wieder am alten Platz. Das **abgetrennte** steht am neuen; seine
  Kennung folgt aus der `umstellung`, gleich in jedem Lauf.
- Sichtungen bleiben an ihrem Platz: Die ab der ersten am neuen Platz gehören dem abgetrennten, mit Rückenbild und
  Lesung. Was an einem Foto hängt (Barcode, `vorgemerkt` mit `bild`), folgt dem Foto.
- Scan, bestätigte Ausgabe, Korrekturen, Vormerkung, Entscheidung, Status, Paket, Ankauf und Freigabe **bleiben beim
  alten Exemplar**. Nur was nach der ersten Sichtung am neuen Platz eingegeben wurde (`zeitpunkt`) und keinen anderen
  Platz nennt, gehört dem abgetrennten. Ohne eigenen Status hat es den Anfangsstatus des Zwecks.
- **Sperre:** Für „Zweites Exemplar“ sind die beiden immer das gleiche Buch, auch ohne ISBN und Scan und in beide
  Richtungen. Ein vorgemerktes Buch bleibt also gesperrt, und das andere ist es mit.
- **Dauerhaft:** Das Programm legt die beiden nie wieder zu einem zusammen. Kommen für eine Sichtung beide in Frage,
  wird gefragt, auch wenn eines besser passt. Zurücknehmen lässt es sich nicht.
- Eine noch unbekannte `umstellung` ist ein offenes Ziel: Das Ereignis wirkt, sobald es sie gibt.

### Wiederholbar

- Zahl der Bücher, Standort, Verlauf und Hinweis folgen aus den Zeiten der Sichtungen und Eingaben, nicht aus der
  Reihenfolge ihres Eintreffens. Trifft eine ältere Sichtung erst später ein, sucht sie nach derselben Regel; sie
  ergänzt dann den Verlauf, der Standort bleibt der jüngste.
- „Zwei“ wird in jedem Lauf neu geprüft: Nachgereichtes kann aus einem Buch zwei machen (trennen wie oben), nie aus
  zweien eines. Trifft die Aufnahme, die ein Umstellen bestätigt hätte, erst nach dem Trennen ein, bleibt es also bei
  zweien. Auch vorhandene Exemplare aus der Zeit vor dieser Regel werden nicht zusammengelegt.
- Im Übrigen **bleibt eine getroffene Zuordnung**: Neue Daten, eine neue Antwort des Modells oder ein geänderter Plan
  ordnen keine Sichtung einem anderen vorhandenen Buch zu. Kommt ein zweites passendes Buch erst nach der Entscheidung
  dazu, wird nicht nachträglich gefragt. Nur in solchen Fällen und in den Kennungen darf sich die Reihenfolge zeigen.
- Die Sichtungen eines Laufs werden nach Zeit, dann Kennung entschieden. Ein zweiter Lauf ändert nichts und fragt das
  Modell nicht noch einmal.

## Besondere Bücher und Sperre

Nur ein Mensch merkt vor: mit `vorgemerkt`, unmittelbar oder über ein zweites Exemplar. Weder Regeln noch KI, Katalogtreffer oder Listen sperren ein Buch.

Jeder Grund ist eine Zeile in `besondere`, mit dem `zeitpunkt` der Eingabe, aus der er folgt. Er verschwindet nie von selbst. Ausgenommen sind Zeilen, die Regeln und KI früher geschrieben haben (`quelle: ki`, `quelle: regel` ohne zweites Exemplar, und die vom zweiten Exemplar übernommenen, sofern ihre Art weder `unbestimmt` ist noch beim Gegenstück von Hand steht): Der nächste Lauf der Pipeline entfernt sie, getroffene Entscheidungen gelten weiter. Gespeicherte KI-Antworten früherer Prompt-Versionen bleiben unverändert; was sie mehr nennen (`hinweise`, `widmung_handschriftlich`, die Merkmale `sammlung` und `erstausgabe_moeglich`), wird nicht mehr gelesen. Ein Exemplar ist **gesperrt**, solange einer seiner Gründe nicht `doch_verkaufen` trägt: in keiner ISBN-Liste, keinem Paket, ohne Verkaufsweg. **Unentschieden** ist es, solange einer gar keine Entscheidung trägt.

- `behalten`, `familie`, `archiv_bibliothek` und `antiquariat` gelten für das ganze Buch.
- `doch_verkaufen` nennt in `arten` (Pflicht) die Arten aller angezeigten Gründe und gilt für Gründe dieser Arten, auch spätere.
- Ein Grund, den `doch_verkaufen` nicht deckt, und jedes jüngere `vorgemerkt` sperren wieder.

| Stand | Status | gesperrt |
| --- | --- | --- |
| unentschieden | `zurueckgehalten` (`entnommen` bleibt) | ja |
| `behalten`, `familie`, `archiv_bibliothek` | `entnommen` | ja |
| `antiquariat` | `antiquariat` | ja |
| `doch_verkaufen` für alle Gründe | aus dem Verkaufsweg | nein |

`abgegeben` bleibt `abgegeben`, spätere Gründe wirken darauf nicht zurück. Von `abgegeben` führt nur ein Mensch zurück, mit `status_geaendert` und nur auf den Anfangsstatus des Zwecks: `offen` beim Auflösen, `vorhanden` in der Bibliothek. Ein jüngeres `status_geaendert` gilt über der Tabelle, hebt aber keine Sperre auf.

Der Server lehnt bei gesperrten Büchern mit `vorgemerkt` ab:

| Ereignis | unentschieden | entschieden |
| --- | --- | --- |
| `paket_zugeordnet` mit Paket, `ankauf_gemeldet`, Status `verkaufen` | ja | ja |
| Status `spenden`, `antiquariat`, `abgegeben` | ja | nein |

`entnommen` und `zurueckgehalten` sind immer erlaubt. Die Pipeline setzt die Sperre in jedem Fall durch.

**Noch nicht verarbeitet:** Der Server lässt ein Exemplar aus Listen, Paketen und Vorschlägen weg, solange dazu eines dieser Ereignisse angenommen, aber nicht verarbeitet ist:

- `vorgemerkt`
- `entscheidung_besonders` außer `doch_verkaufen`
- `status_geaendert` außer auf `verkaufen`
- `ankauf_gemeldet`

Ebenso ein Exemplar mit einem Nachfoto (Aufnahme mit `exemplar`), dessen Abschluss angenommen, das aber nicht verarbeitet ist. In den Antworten des Servers zu Listen und Vorschlägen fehlt es von selbst. In der Paketansicht und in dem, was die App am Handy gespeichert hat, blendet sie ein Buch mit eigenem, abgeschlossenem Nachfoto selbst aus, bis jedes Bild der Aufnahme als `foto` mit `verarbeitet` oder `fehlgeschlagen` gemeldet ist.

Das gilt nur für das genannte Exemplar. Für ein zweites Exemplar desselben Buchs siehe unten „Zweites Exemplar“.

Ein Nachfoto, das der Server endgültig nicht annimmt, blendet nichts aus: Es wartet in der Warteschlange auf den Menschen. Ausnahme ist ein Buch, das in seinem eigenen Nachfoto vorgemerkt wurde. Die App blendet es ab dem Vormerken aus, auch wenn die Aufnahme noch offen oder endgültig abgelehnt ist, denn der Server kann die Vormerkung bis dahin keinem Exemplar zuordnen.

Eine angenommene, aber nicht verarbeitete ISBN-Korrektur (`angabe_korrigiert` mit `feld: isbn`) nimmt das Exemplar nur aus den ISBN-Listen, nicht aus den Vorschlägen. Die App blendet es bis dahin ebenso nur aus den ISBN-Listen aus.

Bei einem `bild` trifft das jedes Exemplar, dessen `verkauf.bilder` es nennt. Beim Ablehnen zählt eine schon angenommene Entscheidung mit: Nach `doch_verkaufen` geht `paket_zugeordnet` sofort durch, wenn `arten` alle Gründe deckt und kein jüngeres `vorgemerkt` offen ist. Diese Regel steht einmal in `core/`; Server und Pipeline nutzen dieselbe.

Verarbeitet ist ein Ereignis, wenn seine Kennung in `verarbeitet` steht. Die Pipeline schreibt diese Zeile erst, nachdem `verkauf`, `isbn_listen`, `pakete` und `besondere` es berücksichtigen, auch wenn ein jüngeres Ereignis es überholt hat; der Server liest `verarbeitet` vor diesen Tabellen. Für ein Nachfoto steht dort die Kennung der Aufnahme: sobald alle seine Bilder fertig sind, auch endgültig gescheiterte, oder die Aufnahme abgelegt ist. Nennt eine abgelegte Datei kein Exemplar mehr, trägt die Pipeline die Kennung aus ihrem Namen ein: Welches Buch es war, weiß nur der Server, und er soll es nicht für immer ausblenden.

**Sperre über ein zweites Exemplar:** Zu ihr gibt es kein eigenes Ereignis, sie muss auch während eines Laufs und nach einem Abbruch halten. Die Pipeline schreibt `verkauf` vor `isbn_listen` und `pakete`. Herausnehmen darf und soll sie vorher; eingetragen wird erst nach `verkauf`. Der Server liest umgekehrt, `verkauf` zuletzt, und zeigt einen Eintrag aus Listen und Paketen nur, wenn das Exemplar in `verkauf` steht und dort `zurueckgehalten` falsch ist.

**Zweites Exemplar:** Ein gesperrtes Buch kann noch einmal im Bestand stehen, vor allem weil beim Scan am Regal der falsche Standort eingestellt ist. Dann bekommt das andere Exemplar Gründe mit `quelle: regel`.

- **Gleiche ISBN** (geltende, gescannte oder die einer Ausgabe, die eine Korrektur von Titel oder Autor verworfen hat, solange niemand die ISBN von Hand nennt): gilt für jedes Exemplar, auch ohne Scan. Auch bei einem echten Doppel fragt die App.
- **Titel und Autor:** Gründe bekommt danach nur ein Exemplar mit eigener gescannter ISBN (Scan oder Barcode) oder ein vom Scan am Regal angelegtes, auch nachdem jemand die ISBN geleert hat. Das Gegenstück kann jedes sein.
  - Titel ohne Artikel, Akzente und Satzzeichen, auch in Umschrift. Ein Untertitel nach einem Doppelpunkt, den nur eine Seite hat, zählt nicht.
  - Autoren widersprechen einander nur, wenn beide bekannt sind und kein Wort mit mehr als einem Buchstaben gemeinsam haben. Ein Autor nur aus Initialen gilt als unbekannt.
  - Zwei Bände sind es nur, wenn beide dieselbe Reihe nennen und verschiedene Nummern in Ziffern haben.
  - Ohne Titel zählt nur die ISBN. Ein noch nicht gelesenes Buch lässt sich nicht vergleichen.
- **Getrenntes Paar und offene Frage** („Umgestellt oder doppelt“): Hier zählen die Bücher als gleich, auch ohne ISBN und Scan.
- **Gegenstück** heißt das gesperrte Buch. Es zählt nur, was auch ohne die Gründe aus diesem Absatz gesperrt ist. Ein Exemplar ohne eigenen Grund, das wegen A gesperrt wurde, ist nie das Gegenstück zu A, auch nicht nach `behalten`.
- **Ausnahme nach dem Entfernen alter Gründe:** Hält am Gegenstück nur noch die Entscheidung zu einem früheren Grund
  aus Regel oder KI, ist dessen Art nicht mehr bekannt: Das zweite Exemplar bekommt `unbestimmt` und ist wieder
  gesperrt, auch wenn es zum alten Grund schon `doch_verkaufen` trug.
- **Zeilen:** je Gegenstück und Art seiner Gründe (ohne Gründe `unbestimmt`) eine, `ausloeser` `<art>/zweitexemplar/<exemplar>`. Der Text nennt Kasten, Boden und Titel des Gegenstücks. Gesperrt, entschieden und freigegeben wird wie bei jedem Grund.
- **Warten:** Solange zu einem gleichen Buch (dieselbe Regel) die Prüfung aussteht, gilt auch dieses Exemplar als noch nicht geprüft, ohne Zeile in `besondere`, auch wenn das andere schon `doch_verkaufen` trägt. Es zählt nur der eigene Prüfstand des anderen, nie sein Warten. Auf ein Buch mit Hindernis wird nicht gewartet.
- **Bis zum Lauf:** Ein Ereignis oder Nachfoto zum ersten Buch hält der Server nur für dieses zurück. Das zweite fällt erst mit dem Lauf heraus, der es verarbeitet.

`vorgemerkt` mit `punkt`, an dem kein Rücken gefunden wird, sperrt alle Bücher des Bildes. Ist auf einem verarbeiteten Bild gar kein Buch gefunden, meldet `results` eine offene `vormerkung`; findet sich später eines, sperrt sie es und die Meldung entfällt.

## Verkauf

- **Status:** Solange kein Mensch einen gesetzt hat, folgt er dem Verkaufsweg.
- **ISBN-Listen** enthalten nur gescannte ISBNs (`isbn_gescannt` oder Barcode einer Buchaufnahme) von Büchern mit Status `verkaufen`, nicht gesperrt und ohne gemeldetes Ankaufsergebnis. Leert oder ändert ein Mensch die ISBN nach dem Scan, zählt der Scan nicht mehr; eine bestätigte Ausgabe ändert daran nichts. Ein Buch kommt erst hinein, wenn es mit `buch_einordnen` eingeordnet ist (geprüft); bis dahin sagt `hinweis` in `verkauf`, dass die Einordnung aussteht. Für `pakete` gilt dasselbe: Die Zuordnung bleibt bestehen und wirkt, sobald die Prüfung gelaufen ist. Nicht gelaufen ist sie auch, solange hochgeladene Fotos zu dem Buch nicht verarbeitet sind.
- **Hindernisse:** Löst sich das durch Warten nicht, sagt `hinweis`, was zu tun ist: Es ist kein Titel bekannt, es kam nie eine brauchbare Antwort, das Rückenbild lässt sich nicht öffnen, oder ein Foto des Buchs (ein Nachfoto oder eine Seite der ersten Einzelaufnahme) ist endgültig gescheitert. Ein späteres gelungenes Foto hebt das nicht auf. Eine App erkennt ein Hindernis an zwei Texten (`Hindernis` in `api/schema.json`): Ist `hinweis` genau einer dieser Texte, kann ein Mensch das Buch freigeben; „Titel eintragen“ löst sich auch durch eine Korrektur des Titels. Jeden anderen Text zeigt die App nur an. Solange etwas aussteht, steht keiner der beiden dort. Ist zum Buch mit `behalten`, `familie`, `archiv_bibliothek` oder `antiquariat` entschieden, ist `hinweis` leer.
- **Freigabe ohne Prüfung:** Bei einem Hindernis ersetzt `entscheidung_besonders` mit `doch_verkaufen` die Prüfung. Die App bietet das nur bei `status` `offen` oder `verkaufen` und `zurueckgehalten` falsch an, sonst führt der Weg über die Gründe. `arten` nennt wie immer die Arten aller Gründe des Buchs aus `besondere` und ist leer, wenn es keine hat. Die Liste zeigt das Ergebnis nach dem nächsten Lauf der Pipeline. Solange die Antwort der KI aussteht, ersetzt nichts die Prüfung; eine Entscheidung, die während des Wartens getroffen wurde, gilt, sobald die Antwort da und unbrauchbar ist.
- **Verfall der Freigabe:** Sie gilt nur, wenn sie jünger ist als die letzte Änderung am Buch, danach braucht es eine neue. Eine Änderung ist
  - eine Aufnahme des Buchs, auch ein neues Regalfoto, auf dem es steht; eine abgelegte Aufnahme zählt mit ihrem Abschluss, sonst mit der spätesten Zeit, die ihre Datei noch nennt, sonst mit dem Ablegen,
  - eine Korrektur, die etwas erstmals oder anders nennt,
  - ein ISBN-Scan mit einer anderen ISBN als der Scan davor,
  - eine andere bestätigte Ausgabe als die davor.

  Der erste Scan und die erste bestätigte Ausgabe heben nichts auf: „scannen“ steht erst nach der Freigabe da, und dabei hält man das Buch in der Hand. Die Gründe eines zweiten Exemplars sperren weiterhin. Verglichen wird ein Scan nur mit dem vorigen Scan, eine bestätigte Ausgabe nur mit der vorigen bestätigten Ausgabe; was die KI las oder der Katalog nannte, zählt nicht. Es zählt die Zeit des Geräts (`zeitpunkt`, `abgeschlossen`), nicht `empfangen` und nicht die Reihenfolge des Eintreffens.
- Eine leer gewordene Liste entfällt in der Antwort.
- **Reihenfolge** von Listen und Vorschlägen: Kasten, Boden, Reihe, Position, Kennung des Exemplars; Leeres zuerst.

## Was das Programm zusätzlich prüft

- `anzahl` ist die Länge von `bilder`; alle Bilder sind da, ihre Prüfsummen stimmen.
- Zeiten sind echte Tage; die Prüfziffer der ISBN stimmt; der Status passt zum Zweck der Sammlung.
- `buchruecken_finden`: Der Rahmen liegt im Bild (`x + breite` und `y + hoehe` höchstens 1). Ragt er nur wenig hinaus (Grenze in `config/`), endet er am Bildrand; die Rohantwort bleibt unverändert. Je Foto gibt es höchstens so viele Funde, wie `config/` erlaubt. Sonst ist die Antwort ungültig.
- `ausgabe_waehlen`: `index` ist kleiner als die Länge der Liste.
- Jahre außerhalb von 1000 bis 2100 aus Katalog oder KI gelten als leer.
- Die Zeilenschemas der Tabellen (`tabellen/<Name>`) prüfen nur Spalten und Typen; erlaubte Werte und Kennungen prüft die Pipeline.

## Tabellen

Alle Tabellen einer Sammlung liegen in ihrem einen Schema, etwa `<katalog>.probe_a.fotos`; die Schicht ist kein Teil des Namens. Bibliothekstabellen gehören nicht zum MVP.

## Benutzen

```toml
[project]
dependencies = ["kolophon-contracts"]

[tool.uv.sources]
kolophon-contracts = { path = "../contracts", editable = true }
```

```python
import kolophon_contracts as vertrag

vertrag.pruefe("api/Info", antwort)           # wirft jsonschema.ValidationError
vertrag.schema("ki/ruecken_lesen")            # für die strukturierte Ausgabe des Modells
vertrag.tabelle("fotos")["spalten"]           # für CREATE TABLE; pflicht heißt NOT NULL
```
