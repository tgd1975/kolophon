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
- **Zeiten** in Silber und Gold stammen aus den Eingaben (Abschluss oder Ereignis), nie aus der Uhr. Einzige Ausnahme neben `laeufe.beginn`: `sichtungen.zugeordnet_um` ist die Startzeit des Laufs, der die Sichtung zugeordnet hat, nach dem Zuordnen nie mehr geändert („Umgestellt oder doppelt“, Regel 9).
- **Funde und Lesungen:** `buchruecken` hält nur den Fund. Lesungen stehen allein in `ki_antworten`, gefunden über Prüfsumme, Modell, Prompt-Version und Versuch. Nur eine gültige zählt; ein Fehlschlag sperrt keinen neuen Versuch.
- **Exemplare bleiben:** Ein neuer Fund gehört zu dem Exemplar, dessen früherer Fund im selben Bild sich am stärksten mit ihm überlappt, ab der Schwelle aus `config/`; je Bild und Finde-Antwort (`ki_antwort_finden`) höchstens ein Fund je Exemplar. Die Antworten werden in der Reihenfolge von `gefunden` zugeordnet, bei Gleichstand nach Kennung. Erst sonst wird zwischen Bildern zusammengeführt, gesucht („Umgestellt oder doppelt“) oder neu angelegt; passen dabei mehrere Exemplare, geht eines mit einem ganz gesehenen Fund vor. Ein Anschnitt (Fund am linken oder rechten Bildrand), dessen Buch erst ein späteres Foto ganz zeigt, ergibt zunächst ein eigenes Exemplar. Sobald die erste Antwort zu jedem Bild seiner Aufnahme zugeordnet ist, geht ein neues Exemplar, das allein aus Anschnitten dieser Antworten besteht, in dem auf, das denselben Rücken ganz zeigt; gesucht wird erst danach. Schon vergebene Exemplare bleiben; zeigt erst eine spätere Aufnahme das Buch ganz, bleiben beide. Die Kennung folgt aus dem Fund, mit dem das Exemplar angelegt wurde, ohne Fund (Buchaufnahme, ISBN-Scan mit Standort) aus Aufnahme oder Ereignis; das aufnehmende Exemplar behält seine, auch wenn ein aufgegangener Anschnitt älter ist. Den Platz am Boden bekommt ein Exemplar, das den Rücken ganz zeigt, vor einem, das nur Anschnitte kennt. Ein neuer Prompt entfernt kein Exemplar.
- **Aufnahmen** stehen erst in `aufnahmen`, wenn alle Bilder da sind und ihre Prüfsummen stimmen.
- **Gedrehte Lesung:** Bleibt die erste Lesung eines Rückens leer, wird er um 180° gedreht noch einmal gelesen. Die `eingabe` dieser Lesung ist die Prüfsumme (SHA-256) aus der Prüfsumme des Ausschnitts und dem Zusatz `gewendet`, unabhängig davon, wie das gedrehte Bild gerechnet wird.
- **Gegenprobe:** Bestätigt nichts den gelesenen Titel, wird das Bild der geltenden Lesung, bei einer gedrehten das gedrehte, ein zweites Mal gelesen, mit derselben Frage. In `config/` ausgeschaltet, wird weder gefragt noch verglichen.
  - **Bestätigt** ist er durch eine gewählte Ausgabe, ein feststehendes Werk („Werk und Ausgabe“), eine gescannte ISBN, einen Titel von Vorderseite, Rückseite oder Impressum, ein zweites Foto des Rückens, auf dem derselbe Titel gelesen wurde, und immer, wenn `bestaetigt` wahr ist, also durch jede Bestätigung oder Berichtigung von Hand. Stimmt die erste Lesung, schickt die App `angabe_korrigiert` mit dem unveränderten Titel.
  - **Gefragt** wird erst, wenn keine Antwort eines Katalogs und keine Wahl des Modells mehr aussteht, und nur, wenn die geltende Lesung vom aktuellen Modell und Prompt stammt. Die `eingabe` ist die Prüfsumme (SHA-256) aus `eingabe`, `modell` und `prompt_version` dieser Lesung und dem Zusatz `gegenprobe`. Fehlt die zweite Antwort, gilt die erste wie bisher, und nichts wartet darauf.
  - **Verglichen** werden die Wörter von Titel und Autor zusammen, ohne Groß- und Kleinschreibung, Akzente, Satzzeichen und Reihenfolge; nennt eine Lesung nur weniger vom Autor, ist das keine Abweichung.
  - **Weichen sie ab,** ist das Buch `unsicher`, und `BuchMeldung.gegenprobe` nennt, was beim zweiten Mal herauskam; `gelesen` bleibt die erste Lesung. Das gilt nur, solange nichts den Titel bestätigt. Übereinstimmung macht nichts sicherer.
- **Einordnung:** Die `eingabe` von `buch_einordnen` besteht aus zwei halben Prüfsummen (je 32 Zeichen von SHA-256): die erste nennt nur das Exemplar (`exemplar:<kennung>`), die zweite folgt aus dem gefragten Text und der Prüfsumme des Rückenbilds. An dieser Form hängt, dass gespeicherte Antworten wiedergefunden werden.
- **Scan am Regal** und **Foto am Regal:** Beide sind Sichtungen; zu welchem Exemplar sie gehören, steht unter „Umgestellt oder doppelt“. Die Zuordnung eines Scans steht auch in `korrekturen` (`feld: isbn_gescannt`).

## Digitaler Zwilling

Die Geschichte eines Buchs entsteht aus den Tabellen ([Entscheidung 0023](../docs/entscheidungen/0023-digitaler-zwilling-aus-belegen.md)). Was sonst verloren ginge, schreibt die Pipeline mit:

- **`ki_eingaben`**, **`ki_prompts`**, **`ki_aufrufe`:** was ein Aufruf genau bekam und was das Modell dabei überlegte. Das verschickte Bild liegt unverändert unter seiner Prüfsumme in `bilder/`. Ein Text, der vor diesen Tabellen gefragt wurde, kommt mit `nachgetragen` dazu, solange er sich noch rechnen lässt.
- **`spuren`:** welcher Beleg zu einem Exemplar gehörte oder gehört. Eine Zeile verschwindet nie, auch nicht, wenn der Beleg an ein anderes Exemplar geht.
- **`laeufe`:** eine Zeile nur für einen Lauf, der etwas geändert hat. `beginn` kommt aus der Uhr, wie sonst nur `zeitpunkt` in Bronze und `sichtungen.zugeordnet_um`.
- **Nur mitgeschrieben:** Kein Ergebnis hängt von diesen Tabellen ab. Fehlen sie oder lassen sie sich nicht schreiben, rechnet die Pipeline dasselbe und läuft weiter.
- **Privat:** `gedanken` und `text` können Titel und Namen enthalten. Sie gehören in kein Protokoll und nicht in den Abgleich mit dem Synology.

## Ereignisse

Jedes hat `kennung`, `geraet`, `zeitpunkt`, `sammlung`, `art`, `daten`.

| `art` | `daten` |
| --- | --- |
| `ausgabe_bestaetigt` | `exemplar`, `ausgabe` |
| `angabe_korrigiert` | `exemplar`, `feld`, `wert` |
| `isbn_gescannt` | `isbn`, dazu `exemplar`, `standort` oder beide; nur `standort`: freiwillig `eigenes_buch` |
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
- **Korrektur:** Sie gilt je Exemplar. Die Pipeline leitet dafür eine eigene Ausgabe mit `quelle: hand` ab; andere Exemplare bleiben unberührt. Nennt die Korrektur Titel oder Autor und ist keine Ausgabe bestätigt, übernimmt die Ausgabe `hand` nichts aus der gewählten, auch nicht ISBN, Verlag und Jahr; außer deren ISBN ist die gescannte. Steht nur das Werk fest („Werk und Ausgabe“), übernimmt sie dessen Angaben, außer die Korrektur nennt Titel oder Autor. Ein Titel oder Autor, der dem Gelesenen gleicht, bestätigt es nur und verwirft nichts. Die gescannte ISBN bleibt stehen, außer ein Mensch nennt selbst eine ISBN: Dann steht diese in der Ausgabe `hand`. `isbn` auf `null` heißt: Das Buch hat keine.
- **Freigabe:** Mit `ausgabe` wirkt sie wie `ausgabe_bestaetigt` (eine Zeile in `korrekturen`, `feld: ausgabe`), aber nur, wenn diese Ausgabe auch ohne jede Freigabe belegt ist („Werk und Ausgabe“); sonst wirkt sie wie mit `null`, auch eine frühere. Mit `null` heißt sie nur „gesehen“: Sie erzeugt keine Korrektur, bestätigt keine Angaben, und die Vorschläge bleiben.
- **Offene Ziele** sind kein Fehler: Der Server nimmt an, die Pipeline bewahrt das Ereignis auf und wendet es bei jedem Lauf neu an.
- **Ablehnung:** Nur ein endgültiger Grund nimmt das Ereignis aus der Warteschlange der App: `schema`, `inhalt_abweichend` (Kennung schon mit anderem Inhalt), `zweck_falsch`, `vorgemerkt`, `isbn_ungueltig`, `plan_widerspruechlich` („Regalplan“). Bei `zeit_falsch`, `geraet_falsch` und `sammlung_falsch` behält sie es, zeigt die Ursache und sendet es später erneut. Stimmt die Uhr des Geräts wieder, darf die App bei `zeit_falsch` den Zeitpunkt neu setzen; die Kennung bleibt, denn der Server hat nichts gespeichert. Dazu zieht sie von allen Zeitpunkten, die mit der falschen Uhr entstanden sind, dieselbe Abweichung ab. So bleibt die Reihenfolge der Eingaben erhalten, und eine alte Entscheidung überholt keine jüngere.

## Werk und Ausgabe

Oft passen mehrere Ausgaben zu einem Buch. Sind sie alle dasselbe Werk, gilt schon, worin sie übereinstimmen
([Entscheidung 0022](../docs/entscheidungen/0022-werk-vor-der-ausgabe.md)). Und eine bestimmte Ausgabe ist belegt oder
nur wahrscheinlich.

- **Möglich** sind die Katalogtreffer mit dem gelesenen Titel, die auch sonst am besten zum Gelesenen passen, nach
  demselben Vergleich wie bei der Wahl der Ausgabe; ein Untertitel, den nur eine Seite nennt, zählt nicht. Gelesen ist,
  womit gesucht wird: was auf den Seiten des Buchs steht, sonst am Rücken. Auch was erst eine lockerere Suche fand, ist
  möglich.
- **Bestimmt** ist eine Ausgabe, die das Modell gewählt oder ein Mensch bestätigt hat; die von Hand berichtigte
  (`quelle: hand`) zählt dafür nicht. Nennt eine gewählte nur andere ISBN als die gescannte, ist sie es nicht, und keine
  ist bestimmt.
- **Das Werk steht fest,** wenn keine Ausgabe bestimmt ist, keine Antwort eines Katalogs und keine Wahl des Modells
  aussteht, mindestens eine Ausgabe möglich ist und für alle möglichen gilt:
  - Der gelesene Autor steht bei jeder. Ist keiner gelesen, nennen alle denselben, und der Katalog hat nicht mehr
    Treffer als abgerufen.
  - Keine nennt eine andere Sprache als gelesen, untereinander auch keine verschiedenen.
  - Keine nennt einen anderen Band als gelesen, untereinander auch keine verschiedenen Bände oder Teiltitel. Ist ein
    Band gelesen, nennt ihn jede. Band ist hier die Zählung des Werks: im Titel, als Bandzählung oder als Nummer einer
    Reihe, die wie das Werk heißt. Die Nummer in einer Verlagsreihe zählt nicht.
- **Zum Werk** gehören Titel, Autoren, Originaltitel, Originalsprache, Originalschreibweise, Umschrift, Themen und Orte.
  Übernommen wird, worin alle übereinstimmen, die es nennen; bei Listen, was alle gemeinsam haben, die etwas nennen.
  Nennen sie verschiedene Untertitel oder Originaltitel, können es zwei Bücher mit gleichem Titel sein: Dann zählt nur,
  was jede nennt. Lauten die Titel nur im Untertitel verschieden, gilt der Titel ohne ihn.
- **Zur Ausgabe** gehört alles andere: Übersetzer, Illustratoren, Reihe, Band, Bände der Reihe, Verlag, Auflage,
  Erscheinungsjahr, Sprache. Übernommen nur, wenn es mindestens zwei Ausgaben sind, jede es nennt, alle übereinstimmen
  und der Katalog nicht mehr Treffer hat als abgerufen. Ist eine ISBN gescannt oder auf einem Foto gelesen und nennt
  keine der möglichen sie, gilt davon nichts. Eine ISBN wird nie übernommen.
- **Verglichen** wird ohne Groß- und Kleinschreibung, Akzente und Satzzeichen, Verlage wie bei der Wahl der Ausgabe;
  geschrieben wird es wie beim ersten Treffer, der es nennt. Widerspricht eine Angabe dem, was am Rücken oder auf den
  Seiten gelesen ist, bleibt ihr Feld im Werk leer, und das Gelesene gilt.
- **Rang der Angaben,** aufsteigend: vom Rücken Gelesenes, Werk, bestimmte Ausgabe, Seiten des Buchs, Mensch. `gelesen`
  bleibt, was am Rücken steht.
- **Tabelle** `werke`: je Exemplar eine Zeile, solange das Werk feststeht; `ausgaben` nennt darin die verglichenen.
  `exemplare.ausgabe` bleibt leer: Ein Werk ist nie eine Ausgabe, und niemand kann es als Ausgabe bestätigen. Berichtigt
  jemand das Buch, entfällt die Zeile: Dann stehen die Angaben in der Ausgabe `hand`.
- **API:** `Exemplar.werk` hat die Felder von `Ausgabe` außer `ausgabe`, `isbn`, `quelle`, `katalognummer` und
  `druckjahr`. Es steht nur da, solange es die Zeile in `werke` gibt, und ist nie `null`. Themen, Orte und die Bände der
  Reihe stehen wie bei `ausgaben` nur in der Tabelle. `BuchMeldung` und `Kandidat` bleiben, wie sie sind: Die App führt
  beide Meldungen zusammen.
- **Belegt** ist eine Ausgabe, wenn ein Mensch sie bestätigt hat oder wenn sie die ISBN nennt, die gescannt ist, auf
  einem Foto des Buchs steht (Impressum, Rückseite) oder von einem Menschen kommt. Auch eine von Hand berichtigte ohne
  ISBN ist belegt; stammt ihre ISBN nur aus der gewählten, bleibt sie so wahrscheinlich wie diese. Jede andere gewählte
  ist **wahrscheinlich**: Dann ist `Exemplar.ausgabe_wahrscheinlich` `true`, sonst fehlt das Feld. So bekommt nur ein
  betroffenes Exemplar eine neue Änderungsnummer.
- **Freigabe vieler Bücher** bestätigt keine wahrscheinliche Ausgabe („Freigabe“ unter „Ereignisse“). Das entscheidet
  die Pipeline, nur sie kennt die Belege. Die App zeigt das Buch danach weiter als wahrscheinlich. Bestätigen geht
  einzeln.
- **Verkauf:** In eine ISBN-Liste kommt wie bisher nur eine gescannte ISBN, in ein Paket nur, was ein Mensch zuordnet.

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
- **Pipeline:** Sie bewahrt die Ereignisse auf wie alle anderen. An den Angaben eines Buchs ändert der Plan nichts; er
  sagt nur, welche Kästen zur selben Wohnung gehören („Umgestellt oder doppelt“).
- **`boden` und Plan:** Sie stimmen überein, wenn der `boden` vom Etikett oder aus der Eingabe kommt. Bei
  Kastenaufnahmen ohne Etikett nummeriert die Pipeline bisher nur Reihen mit Büchern und kennt `OBEN` nicht: Leere
  Fächer und Bücher obenauf verschieben dort die Nummern.

## Umgestellt oder doppelt

Ein Buch, das in derselben Wohnung an einem anderen Platz auftaucht, als im Bestand steht, ist **umgestellt**, kein
zweites Exemplar (Konzept; [Entscheidung 0020](../docs/entscheidungen/0020-umgestellt-statt-doppelt.md)). Im Zweifel
umgestellt, denn das lässt sich berichtigen. Jede Sichtung wird einmal entschieden und gespeichert; danach ändern daran
nur noch eine Eingabe des Menschen oder Regel 6. Unabhängigkeit von der Reihenfolge des Eintreffens ist nicht
versprochen. Verlangt ist: Ein zweiter Lauf mit demselben Bestand ändert nichts.

### Begriffe

- **Platz** (Regeln 3, 4, 6 und 7): Kasten und Fach (`boden`); ein fehlendes Fach widerspricht keinem.
- **Wohnung:** die `wohnung` des Regals, in dem der Kasten laut geltendem Plan steht. Derselbe Kasten ist immer dieselbe
  Wohnung. Steht von zweien einer in keinem Regal, ist es nur dann sicher dieselbe, wenn der Plan der Sammlung höchstens
  eine Wohnung nennt. Ohne Regalplan sind also alle Kästen eine Wohnung.
- **Durchgang:** Regalaufnahmen (`kasten`, `regalfoto`) einer Sammlung, bei denen vom `abgeschlossen` der einen bis zum
  `begonnen` der nächsten nie länger als die Pause vergeht, ein Wert in `config/`.
- **Rückenvergleich:** `ki/ruecken_vergleichen`, der ältere Rücken zuerst. `gleich` heißt `passt`, `verschieden` heißt
  deutlich verschieden, `unklar` heißt `unklar`, ebenso jedes Urteil unter der Schwelle aus `config/`.

### Suchen

1. **Sichtung** ist ein Rücken je Kasten- oder Regalaufnahme (die zusammengeführten Funde ihrer Bilder zählen als
   einer), eine Einzelaufnahme ohne `exemplar` oder ein `isbn_gescannt` mit `standort`. Ein Nachfoto (Aufnahme mit
   `exemplar`) ist keine und stellt nichts um; es gilt wie bisher.
2. **Erst am Platz,** wie bisher: ein Fund nach der Lage („Exemplare bleiben“), ein Scan nach der ISBN unter den Büchern
   ohne gültigen Scan. Am Platz steht, wer laut Bestand jetzt dort ist. Beim Scan gilt die ISBN mit bestätigter Ausgabe
   und Korrekturen; verglichen werden der Kasten, dazu Raum, Boden, Reihe und Position, soweit genannt; bei mehreren das
   erste nach Reihe, Position, Kennung. Haben dort nur Bücher mit Scan diese ISBN, steht ein weiteres Exemplar daneben;
   anderswo wird nicht gesucht. Widersprechen sich am Platz Titel oder Band zweier Durchgänge, ist es nicht dasselbe
   Buch. Alle Sichtungen eines Laufs werden zuerst am Platz gesucht, dann die übrigen in der Wohnung, je nach Zeit (des
   Geräts: `abgeschlossen` oder `zeitpunkt`), dann Kennung.

   Ist das Buch, das die Lage nennt, gesperrt und widersprechen nur Titel oder Band, zählt es für die Sperre als
   das gleiche Buch („Zweites Exemplar“).

   **Der Reihe nach,** ohne Rückenvergleich und ohne Modell: Was in einem Fach, das der Bestand schon kennt, nach
   Lage und Regel 3 kein Exemplar findet, gilt der Reihenfolge nach als eines der dort von dieser Aufnahme nicht
   gesehenen. Gelesene Rücken kommen zuerst zu ähnlich betitelten Büchern. Dann zählt die Reihe: zwischen denselben
   Ankern, bei gleicher Zahl eins zu eins. Anker sind alle Sichtungen der Aufnahme im Fach, auch die früher
   entschiedenen; Anfang und Ende des Fachs zählen mit. Was übrig ist, geht in einem zweiten Durchgang der Reihe
   nach gegen die übrigen nicht gesehenen im ganzen Fach. Neu wird nur, was deren Zahl übersteigt oder allen
   verbliebenen widerspricht. Nie gegen widersprechenden Titel oder Band der geltenden Angabe, also auch der aus
   gescannter oder bestätigter Ausgabe und aus Korrekturen, und nie an ein `abgegebenes` Exemplar. Dieselbe Lesung
   wie früher widerspricht nie; ähnlich sind Titel ab `titel_aehnlich_ab` aus `config/schwellen.toml`. Ein gelesener
   Rücken, dessen Buch laut Bestand anderswo in der Wohnung steht, nimmt keines ohne Titel. Auch hier scheidet aus,
   wer im selben Durchgang an einem anderen Platz fotografiert wurde (Regel 4). Wer wartet (Regel 12),
   hält seinen Platz in der Reihe; solange ein unlesbarer Rücken wartet, sind die nicht gesehenen Bücher seines
   Fachs seine Kandidaten (Regel 8).

   Eingaben eines Menschen (Scan, Korrektur, Bestätigung, Vormerkung, Status) bleiben beim Exemplar. Ist die Zahl
   der Rücken ohne Buch ungleich der Zahl der nicht gesehenen Bücher und steht ein gesperrtes Exemplar zur Wahl,
   zählt es für die Sperre für jeden dort zugeordneten oder neu angelegten Rücken als das gleiche Buch, außer der Rücken
   kam über einen ähnlichen Titel zu seinem Buch oder widerspricht dem gesperrten.
   Bleibt sonst ein Rücken übrig, zählt es auch für ihn.
3. **Im selben Kasten,** ohne Rückenvergleich: erst unter den Kandidaten (Regel 4) im Fach der Sichtung oder ohne Fach,
   passt dort keiner, unter den übrigen im Kasten – unter diesen nur bei einem Fund auf einer Aufnahme des ganzen Kastens
   (`art: kasten`) oder bei einem Scan, wenn der Kandidat noch keinen gültigen Scan hat. Ist es genau einer, bekommt er
   den neuen Platz, ohne Hinweis; bei mehreren gilt Regel 4. Gehört ein Treffer zu einem getrennten Paar, gilt Regel 7.
4. **Sonst in der ganzen Wohnung,** innerhalb der Sammlung. Kandidat ist das gleiche Buch: gleiche ISBN, sonst gleicher
   Titel, Autor und Band, verglichen wie unter „Zweites Exemplar“; über den Titel nie eines mit einer anderen gescannten
   oder von Hand genannten ISBN. Nicht in Frage kommt,
   - wer `abgegeben` ist,
   - wer schon eine andere Sichtung derselben Aufnahme ist: Zwei Rücken einer Aufnahme gehen nie an dasselbe Exemplar,
     auf keinem Weg, auch nicht durch eine Antwort,
   - bei einem Fund, wer im selben Durchgang an einem anderen Platz fotografiert wurde; je Platz zählt nur die jüngste
     fertige Aufnahme des Durchgangs (eine des ganzen Kastens für alle seine Fächer), Scans zählen nie,
   - außer bei Regel 3: wessen Rücken deutlich verschieden ist.

   Wer nur wegen des Durchgangs, des Rückens oder einer Angabe aus Werk oder wahrscheinlicher Ausgabe ausscheidet, zählt
   für die Sperre als das gleiche Buch („Zweites Exemplar“). Keiner: eigenes Buch. Genau einer, sicher dieselbe Wohnung:
   umgestellt. Sonst Frage. Ein Buch in einer anderen Wohnung ist kein Kandidat. Ist die Sichtung älter als die letzte
   des Kandidaten, gehört sie zu ihm, stellt aber nichts um und trennt nichts; das gilt auch in den Regeln 3, 6 und 8.
5. **Rückenvergleich** `passt` oder `unklar`. Fehlt an einem Platz das Rückenbild, etwa beim Scan, ist er `unklar`; das
   `null` beim Bild sagt, wo. Ergebnis und beide Bilder stehen dann fest; ein späteres Foto ändert den Hinweis nicht.
   Solange die Antwort des Modells fehlt, bleibt die Sichtung offen; ist der Aufruf aufgegeben (Regel 12), ist er
   `unklar`.

### Zurück am alten Platz

6. **Der alte Platz zeigt das Buch wieder:** Das kann nur ein Fund an dem Platz, von dem zuletzt umgestellt wurde, den
   die Regeln 2 und 3 nicht zugeordnet haben. Gab es seit der letzten Sichtung dort eine fertige Aufnahme dieses Fachs
   (war keines bekannt: des ganzen Kastens) ohne das Buch, ohne Unlesbares und ohne gemeldete Lücke im Fach, ist es
   zurückgestellt, also Regel 4 und 5. Sonst wird getrennt (Regel 7). Die Aufnahme darf vor oder nach der Sichtung am
   neuen Platz liegen: Der Rundgang „erst alter, dann neuer Kasten“ zählt also.
7. **Trennen,** durch Regel 6 oder `doch_zwei_buecher` mit der `umstellung` aus dem Hinweis: Das alte Exemplar behält
   seine Kennung, steht wieder am alten Platz (ein später von Hand genannter Standort gilt) und behält **alle** Eingaben,
   auch spätere. Das neue bekommt nur die Sichtungen seit dem Umstellen, die nicht am alten Platz waren, also Funde und
   Scans mit `standort`, auch solche, die das alte `exemplar` nennen; was an einem Foto hängt (Barcode, `vorgemerkt` mit
   `bild`), folgt dem Foto. Seine Kennung folgt aus der `umstellung`. Für die Sperre sind beide immer das gleiche Buch
   („Zweites Exemplar“). Das Programm legt sie nie wieder zusammen; kommen für eine Sichtung beide in Frage, wird gefragt.

### Frage und Sperre

8. **Frage** (`umstellfrage`, Gründe `mehrere_passen`, `wohnung_unbekannt`): Die Sichtung bleibt offen, bei Foto wie
   Scan; ein vorläufiges Exemplar gibt es nicht. Die Antwort `umstellung_geklaert` nennt mit `gemeint` einen Kandidaten
   oder `null` für ein eigenes Buch. Wirksam ist sie nur, wenn sie einen Kandidaten dieser Frage in dieser Sammlung oder
   `null` nennt; die erste wirksame gilt, danach hilft `doch_zwei_buecher` oder `standort_geaendert`. Bis dahin bleiben
   Frage und Sperre. Jeder Lauf prüft offene Sichtungen neu, bis sich nichts ändert: Bleibt genau ein Kandidat, gilt
   Regel 4, bleibt keiner, ist es ein eigenes Buch. Am Platz gilt eine offene Sichtung wie ein Buch: Ein neuer Fund, den
   Regel 2 ihr zuordnet, gehört zu ihr. Ihre Bilder stehen bei jedem Kandidaten in `verkauf.bilder`, damit der Server ihn
   bei einer Vormerkung schon vor dem nächsten Lauf zurückhält; ist eines vorgemerkt, sind alle zurückgehalten.
9. **Sperre:** Kommt mit einer Sichtung eine Vormerkung (`vorgemerkt` mit `bild`) zu einem vorhandenen Buch, sperrt sie
   es, bis ein Mensch nach dem Zuordnen entscheidet, auch wenn es früher `doch_verkaufen` trug. „Nach dem Zuordnen“
   (auch in Regel 13) heißt: `empfangen` jünger als `zugeordnet_um` der Sichtung, der Startzeit des Laufs, der sie
   zugeordnet hat (die Ausnahme unter „Zeiten“). Für die Sperre zählt das Spätere aus `zugeordnet_um` und dem
   `empfangen` der Vormerkung, und auch der `zeitpunkt` der Entscheidung muss jünger sein: Was ohne Verbindung davor
   entschieden wurde, hebt sie nicht auf.

### Scan und Warten

10. **Scan mit `exemplar` und `standort`:** Das genannte Buch steht jetzt dort, ohne Suche, mit Hinweis. Liegt der Platz
    in einer anderen Wohnung, zählt der Scan, der Platz bleibt.
11. **Ausdrücklich neu:** `isbn_gescannt` mit `standort` hat das freiwillige Feld `eigenes_buch` (`true`). Dann wird gar
    nicht gesucht, auch nicht am Platz, sondern ein eigenes Buch angelegt. Nicht zusammen mit `exemplar`.
12. **Warten:** Ein Scan bleibt offen, solange am selben Kasten eine Aufnahme wartet, bei einem Buch dort ohne Scan eine
    Abfrage oder Wahl aussteht oder die Katalogabfrage zu seiner ISBN, diese höchstens bis sie aufgegeben ist; auf die
    ganze Wohnung wartet er nicht. Ein Fund wartet, solange bei einem nur gescannten Buch der Wohnung die Katalogabfrage
    aussteht, höchstens bis sie aufgegeben ist. Aufgegeben ist eine Abfrage oder ein Aufruf nach so vielen gescheiterten
    Versuchen, wie `config/` sagt.

### Hinweis und Tabelle

13. **Hinweis** `umgestellt` in der Rückmeldung `buch`: das jüngste Umstellen mit `unklar`, das nach dem Zuordnen noch
    niemand bestätigt hat, sonst das jüngste. Er entfällt mit `standort_geaendert`, mit `freigegeben` für das Buch, durch
    Trennen oder wenn das Buch wieder am alten Platz steht. Bei `unklar` zeigt die App ihn im Posteingang.
14. **Tabelle** `sichtungen`: je Sichtung, welchem Exemplar sie gehört und wie entschieden wurde, samt Frage, Umstellen
    und wer für die Sperre als gleich zählt. Sie führt; `exemplare.buchruecken` und `korrekturen` folgen ihr. Was beim
    Einführen schon ein Exemplar hat, wird ohne Suche als `platz` übernommen; Regel 9 gilt dafür nicht.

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

Führt `verkauf` ein Buch als `zurueckgehalten`, ohne dass Gründe und Entscheidungen das erklären („Umgestellt oder doppelt“, Regeln 8 und 9), und steht keine Entscheidung zu ihm aus, gilt es beim Server als unentschieden.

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

**Zweites Exemplar:** Ein gesperrtes Buch kann noch einmal im Bestand stehen, etwa als echtes Doppel oder in einer anderen Wohnung. Dann bekommt das andere Exemplar Gründe mit `quelle: regel`.

- **Gleiche ISBN** (geltende, gescannte oder die einer Ausgabe, die eine Korrektur von Titel oder Autor verworfen hat, solange niemand die ISBN von Hand nennt): gilt für jedes Exemplar, auch ohne Scan. Auch bei einem echten Doppel fragt die App.
- **Titel und Autor:** Gründe bekommt danach nur ein Exemplar mit eigener gescannter ISBN (Scan oder Barcode) oder ein vom Scan am Regal angelegtes, auch nachdem jemand die ISBN geleert hat. Das Gegenstück kann jedes sein.
  - Titel ohne Artikel, Akzente und Satzzeichen, auch in Umschrift. Ein Untertitel nach einem Doppelpunkt, den nur eine Seite hat, zählt nicht.
  - Autoren widersprechen einander nur, wenn beide bekannt sind und kein Wort mit mehr als einem Buchstaben gemeinsam haben. Ein Autor nur aus Initialen gilt als unbekannt.
  - Zwei Bände sind es nur, wenn beide dieselbe Reihe nennen und verschiedene Nummern in Ziffern haben.
  - Ohne Titel zählt nur die ISBN. Ein noch nicht gelesenes Buch lässt sich nicht vergleichen.
  - Was nur aus dem Werk oder einer wahrscheinlichen Ausgabe stammt („Werk und Ausgabe“), kann hier eine Übereinstimmung schaffen, aber keine aufheben, auch wenn es inzwischen in einer Ausgabe `hand` steht: Ein falsches höbe sonst eine Sperre auf. Beim Suchen nach umgestellten Büchern zählt es wie jede Angabe.
- **Getrenntes Paar, Durchgang und Rücken:** Dafür gelten zusätzlich die Regeln 7 und 4 unter „Umgestellt oder doppelt“.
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
