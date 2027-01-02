# Pipeline

Macht aus den Aufnahmen und Ereignissen einer Sammlung Bronze, Silber, Gold Verkauf und die Einträge für die Apps. Lokal wie in
Databricks derselbe Code, nur über Spark Connect. Vertrag: [contracts/README.md](../contracts/README.md), Fachlogik:
`core/`.

## Ein Lauf

```sh
uv run --project lokal kolophon-lokal start
eval "$(uv run --project lokal kolophon-lokal status --env)"
uv run --project pipeline kolophon-pipeline lauf --sammlung <kennung> --zweck aufloesen
```

| Option | Bedeutung |
| --- | --- |
| `--sammlung`, `--zweck` | Pflicht; `aufloesen` oder `bibliothek` |
| `--schema` | Vorgabe und einzig erlaubter Wert: die Kennung mit `_` statt `-` |
| `--wurzel` | Wurzel der Bilder, sonst `KOLOPHON_BILDER` |
| `--neu-lesen` | mit aktuellem Prompt und Modell neu fragen, auch Gelesenes. Kostet |

Der Server ruft das auf, mit dem Befehl aus `config/server.toml`, `[pipeline]`, im Ordner des Repositories. Er
braucht dafür nichts weiter als seine eigene Umgebung.

Aus der Umgebung kommen `SPARK_REMOTE`, `KOLOPHON_KATALOG`, `MISTRAL_API_KEY` (Name in `config/ki.toml`) und, wenn
nötig, `KOLOPHON_REGELN` und `KOLOPHON_PROMPTS`. Ohne Schlüssel wartet, was das Modell bräuchte.

Exit 0: durchgelaufen, auch wenn Fotos noch warten (dann steht der Grund in `auftraege` und im Posteingang; warum ein
Buch noch nicht eingeordnet ist, steht nur im Protokoll). Exit 1:
abgebrochen, 2: falscher Aufruf, 130: mit Strg+C beendet, etwa weil der Server endet; der nächste Lauf holt nach.
Das Protokoll nennt Kennungen, Codes und Stellen im Programm, nie Werte. Je Sammlung läuft auf einem Rechner nur ein Lauf, ein zweiter wartet (Sperrdatei `.lauf.lock` im Ordner der Sammlung). Die Sperre
hält der Python-Prozess: Bricht der Server `uv` nach seiner Zeitgrenze ab, läuft kein zweiter Lauf daneben. Liegt dort
die Marke `.wiederherstellung-laeuft` einer abgebrochenen Wiederherstellung ([`sicherung/`](../sicherung/README.md)),
läuft nichts.

### Vorhandene Tabellen

Fehlt einer vorhandenen Tabelle eine Spalte des Vertrags, bricht der Lauf vor dem ersten Schreiben ab und nennt
Tabelle und Spalten. Ein Lauf ändert nie selbst ein Schema. Welche freiwilligen Spalten fehlen, nennt

```sh
uv run --project pipeline kolophon-pipeline anpassen --sammlung <kennung>
```

Erst mit `--ausfuehren` ergänzt der Befehl sie. Vorher wird gesichert, mit
[`kolophon-sicherung sichern`](../sicherung/README.md); diese Sicherung lässt sich auch danach zurückspielen. Im echten
Bestand ist das eine Migration und braucht eine Freigabe. Pflichtspalten ergänzt auch er nicht.

Mit `--json` gibt der Befehl zusätzlich `{"fehlt": {…}, "unbekannt": {…}}` auf die Standardausgabe; `unbekannt` sind
Spalten, die dieser Stand nicht kennt. Lesen stören sie nicht, aber jedes Schreiben scheitert daran, etwa nach einem
Wechsel auf einen älteren Stand. Ohne `--ausfuehren` wartet er dabei auf keinen laufenden Lauf.

Läuft der [Dauerbetrieb](../betrieb/README.md), nimm die Programme seiner Kopie
(`~/.local/share/kolophon/betrieb/aktuell/pipeline/.venv/bin/kolophon-pipeline`, `…/sicherung/.venv/bin/kolophon-sicherung`):
Der Arbeitsordner kann auf einem anderen Stand sein.

## Schritte

In dieser Reihenfolge, jeder wiederholbar:

| Schritt | Ergebnis |
| --- | --- |
| `eingang`, `ereignisse` | `aufnahmen`, `fotos`, `buchseiten`, `ereignisse` |
| `finden`, `lesen`, `seiten` | `ki_antworten`, `buchruecken` und die Ausschnitte |
| `bestimmen` | `katalogantworten`; das Modell wählt nur aus den Treffern. Hier entsteht der Bestand des Laufs, samt Rückenvergleich (`ruecken_vergleichen`) beim Umstellen |
| `einordnen` | je Buch eine Antwort von `buch_einordnen` in `ki_antworten`; nicht in der Bibliothek |
| `silber` | zuerst `sichtungen`, dann `exemplare`, `ausgaben`, `vorschlaege`, `korrekturen`, `standorte`, `statusverlauf` |
| `spuren` | `spuren`: welcher Beleg zu welchem Exemplar gehörte; dazu Textfragen von früher in `ki_eingaben` |
| `gold_verkauf` | `besondere`, `verkauf`, `isbn_listen`, `pakete`, `kennzahlen`, danach `verarbeitet`; nicht in der Bibliothek |
| `auftraege`, `rueckmeldungen`, `aenderungen`, `thumbnails`, `laeufe`, `stand` | Stand je Foto, nummerierte Einträge, kleine Bilder, eine Zeile je Lauf mit Änderungen, `stand.json` zuletzt |

`stand.json` nennt den Beginn des letzten Laufs, der etwas übernommen oder geändert hat.

Silber wird aus Bronze neu gerechnet; dafür geht kein Aufruf hinaus. Eine gespeicherte Antwort gilt weiter, auch nach
einem neuen Prompt, bis `--neu-lesen` sie ersetzt. Was ein Mensch bestätigt hat, bleibt. Nennt eine
Bestätigung oder Freigabe eine Ausgabe, die keine Suche mehr liefert, etwa weil enger gesucht oder anders
zusammengelegt wird, kommt ihre Zeile aus den gespeicherten Katalogantworten.

Eine Korrektur von Hand ergibt je Exemplar eine eigene Ausgabe (`quelle: hand`). Wird der Titel oder der Autor
berichtigt, ohne dass eine Ausgabe bestätigt ist, war die gewählte die eines anderen Buchs: Von ihr bleibt nichts, auch
nicht ISBN, Verlag und Jahr (`core`, `ki_angaben.wahl_widerlegt`). Was am Rücken oder auf den Seiten gelesen, gescannt
oder von Hand eingegeben wurde, bleibt; der Rest bleibt leer. Nennt die Ausgabe die gescannte ISBN, bleibt sie. Eine
Korrektur anderer Felder ändert nur diese.

## Umgestellt oder doppelt

Ob ein Rücken, ein einzeln aufgenommenes Buch oder ein Scan am Regal ein vorhandenes Exemplar ist, entscheidet `core`
(`umstellen`; contracts/, „Umgestellt oder doppelt“). `umstellung.py` sammelt dafür, was in diesem Lauf noch offen ist,
`sichten.py` beschreibt es. Jede Entscheidung steht in `sichtungen` und wird nicht noch einmal getroffen.
`exemplare.buchruecken` und `korrekturen` folgen der Tabelle; sie wird deshalb vor ihnen geschrieben.

- **Was vorher zugeordnet war,** übernimmt der erste Lauf ohne Suche als `platz` (`zeilen.uebernommen`).
- **Rückenvergleich:** nur, wenn ISBN oder Titel, Autor und Band schon passen; der Reihe nach im Fach nie. Gefragt
  wird im Schritt `bestimmen`, die anderen Schritte nehmen die gespeicherte Antwort. Fehlt die Antwort des Modells,
  bleibt die Sichtung offen.
- **Zuordnungszeit:** `zugeordnet_um` ist die Startzeit des Laufs (`Kontext.beginn`), neben `laeufe.beginn` die einzige Zeit aus der Uhr.
- **Warten:** Worauf eine Entscheidung warten müsste, eine Katalogabfrage oder die Wahl der Ausgabe, fragt `bestimmen`
  vor dem Entscheiden. Aufgegeben ist eine Abfrage nach `versuche_bis_aufgegeben` in `config/kataloge.toml`, ein
  Aufruf nach dem gleichnamigen Wert in `config/ki.toml`.
- **Schwellen:** Pause zwischen zwei Durchgängen, die Sicherheit des Vergleichs (für „gleich“ und „verschieden“
  getrennt) und die Ähnlichkeit zweier gelesener Titel stehen in `config/schwellen.toml`.
- **Einträge für die Apps:** der Hinweis `umgestellt` am Buch und die Frage `umstellfrage`.

## Mitschreiben für den digitalen Zwilling

Damit sich später je Buch alles nachlesen lässt ([Entscheidung 0023](../docs/entscheidungen/0023-digitaler-zwilling-aus-belegen.md)),
hebt jeder Lauf zusätzlich auf:

- **Die Frage:** `mitschrift.py` speichert vor jedem Aufruf Text und Bild genau so, wie das Modell sie bekommt
  (`ki_eingaben`, `bilder/<sha256>.jpg`), und den Prompt samt Schema (`ki_prompts`).
- **Die Überlegung** des Modells, auch zu einer unbrauchbaren Antwort (`ki_aufrufe`). Sie ist nie Grundlage eines Ergebnisses.
- **Die Zuordnung:** `spuren` wird nur ergänzt. Gehört ein Beleg nach einer Korrektur nicht mehr zum Buch, bleibt seine
  Zeile.
- **Den Lauf:** `laeufe` nennt Commit, Prüfsumme von `config/` und `prompts/`, Modell und die Nummern, die der Lauf
  vergeben hat.

Alle fünf Tabellen sind neu und entstehen beim nächsten Lauf von selbst. Was vorher gefragt wurde, lässt sich nur zum
Teil nachtragen: Textfragen werden neu zusammengesetzt und zählen nur, wenn ihre Prüfsumme zur gespeicherten Antwort
passt (`nachgetragen`). Gesendete Bilder brauchen Platz; gleiche werden nur einmal abgelegt.

## Besondere Bücher und Verkauf

Alle Regeln stehen in `core/`: Gründe und Prüfstand (`hinweise.alle_gruende`), Weg, Status und Freigabe
(`bewertung.bewerte_exemplar`), die Listen (`isbn_listen`). `bewerten.py` ruft sie mit dem Gespeicherten auf,
`config/verkaufsregeln.toml` gibt die Werte. Als besonders merkt nur ein Mensch ein Buch vor.

- **Geprüft** ist ein Buch erst, wenn die Kataloge geantwortet haben, keine Wahl der Ausgabe aussteht, keine
  hochgeladenen Fotos zu ihm noch warten, sein Titel bekannt ist und die Antwort von `buch_einordnen` zu den jetzigen
  Angaben brauchbar ist. Vorher steht es in keiner Liste und keinem Paket (`core`, `hinweise.pruefstand`).
- **Löst sich das nicht durch Warten,** nennt `verkauf.hinweis`, was zu tun ist: „Titel eintragen“, oder „Von Hand
  prüfen“, wenn nie eine brauchbare Antwort kam, das Rückenbild da ist, sich aber nicht öffnen lässt, oder ein Foto
  des Buchs endgültig gescheitert ist, ein Nachfoto oder eine Seite der ersten Einzelaufnahme. Solange etwas
  aussteht, auch die Antwort der KI, steht dort keines von beiden; ist zum Buch `behalten` oder Ähnliches
  entschieden, bleibt die Spalte leer. Fehlt das Rückenbild ganz, wartet das Buch: Die Datei kann noch kommen.
- **Freigabe:** Ein `doch_verkaufen` des Menschen ersetzt dann die Prüfung, wenn es jünger ist als die letzte
  Änderung am Buch (contracts/, „Verfall der Freigabe“; `core`, `sperre.angaben_geaendert`).
- **Nachfotos** stehen in `verarbeitet`, sobald alle ihre Bilder fertig und eingerechnet sind oder die Aufnahme
  abgelegt ist, auch wenn die abgelegte Datei kein Exemplar mehr nennt. Bis dahin lässt der Server das Buch weg.
  Nach einem Update dieser Regeln einmal einen Lauf anstoßen (`kolophon-pipeline lauf`): Erst er trägt ein, was
  frühere Läufe nicht eingetragen haben.
- **Abgelegte Aufnahmen** mit unbrauchbarer Abschlussdatei vermerkt die Pipeline in `abgelegt/aufnahme-<aufnahme>.json` mit der Zeit des Ablegens.
  Sie zählt nur, wenn die Datei selbst keine lesbare Zeit mehr nennt; fehlt der Vermerk dann, holt ein Lauf ihn nach
  (`schritte/dateien.py`).
- **Eingabe von `buch_einordnen`:** Titel, Personen, Verlag, Jahre, Sprache, Reihe, Themen, Orte und das Rückenbild.
  Ändern sie sich, wird neu gefragt. Die Spalte `eingabe` besteht aus zwei halben Prüfsummen: erst die des Exemplars,
  dann die der Angaben. Diese Form bleibt, damit gespeicherte Antworten wiedergefunden werden.
- **Gründe** kommen nur aus Vormerkungen und vom zweiten Exemplar und verschwinden nie. Zeilen, die Regeln und KI
  früher in `besondere` geschrieben haben, entfernt der nächste Lauf; Entscheidungen dazu gelten weiter
  (contracts/). Was frühere Prompt-Versionen mehr nannten, auch die
  Merkmale `sammlung` und `erstausgabe_moeglich`, wird in gespeicherten Antworten überlesen.
- **Vor dem Aktualisieren auf diesen Stand**, noch mit dem bisherigen: in der App unter „Besondere“ durchsehen, was
  gesperrt bleiben soll, diese Bücher von Hand vormerken (Buch antippen, „Vormerken“), den Lauf abwarten, den Server
  beenden und [sichern](../sicherung/README.md). Erst dann aktualisieren: Der Server startet beim Hochfahren und nach
  jeder Eingabe selbst einen Lauf. Der erste mit dem neuen Stand entfernt die alten Gründe aus Regeln und KI, und ein
  Buch ohne Vormerkung und ohne Entscheidung ist danach frei.
- **Zweites Exemplar:** Steht ein gesperrtes Buch noch einmal im Bestand (gleiche ISBN, auch die einer
  verworfenen Ausgabe; mit eigener gescannter ISBN
  auch Titel und Autor; oder beim Umstellen nur wegen Durchgang oder Rücken ausgeschieden), bekommt das andere einen Grund (`core`, `zweitexemplar`; contracts/, „Zweites Exemplar“).
  `bewerten` prüft das, nachdem alle Sperren feststehen. Solange beim einen die Prüfung aussteht, gilt auch das andere
  als ungeprüft, ohne Zeile in `besondere`.
- **Reihenfolge beim Schreiben:** Zuerst geht aus `isbn_listen` und `pakete`, was nicht mehr hineingehört, und in
  `verkauf` steht, was neu gesperrt ist. Dann `besondere`, `verkauf`, `isbn_listen`, `pakete`, `kennzahlen`. So steht
  auch nach einem Abbruch kein gesperrtes Buch in einer Liste.
- **Verarbeitet** ist ein Ereignis, wenn alle Exemplare, die es trifft, bekannt sind.

### Kennzahlen

Je Kennzahl eine SQL-Datei in `src/kolophon_pipeline/sql/`, mit `{tabelle}` als Platzhalter; `kennzahlen` hält ihren
Stand. Das Dashboard kann dieselben Abfragen nehmen.

| Kennzahl | Zählt |
| --- | --- |
| `uebrig_je_kasten` | Bücher je Kasten, ohne abgegebene und entnommene |
| `je_schritt` | alle (`erfasst`) und je Status |
| `ankauf_gescannt`, `ankauf_angenommen` | je Gattung die Bücher mit Antwort eines Ankäufers, davon die genommenen |
| `besondere`, `besondere_offen` | Bücher je Art des Werts, davon ohne Entscheidung |
| `offene_pruefungen` | nicht bestätigt, nicht sicher erkannt, nicht abgegeben |
| `ki_kosten_usd` | alle KI-Aufrufe der Sammlung |
| `trefferquote` | die Sprachen des Bestands, ohne Wert: Er ist noch nicht gemessen |

## Kosten

`config/ki.toml` nennt Modell und Preise. Es gilt das Ausgabenlimit, das beim Anbieter eingestellt ist. Zusätzlich lässt
sich dort ein eigenes Tageslimit je Sammlung setzen: Dann wird vor jedem Aufruf der teuerste Fall dazugerechnet, und
passt er nicht mehr, wartet der Rest bis zum nächsten Tag (UTC). Aufrufe, die noch laufen, zählen mit ihrer Reserve.

**Gleichzeitig:** Bis zu `gleichzeitige_aufrufe` (`config/ki.toml`) laufen zugleich, 1 heißt einer nach dem anderen.
Nebenher läuft nur der Aufruf selbst; ausgewertet und gespeichert wird in fester Reihenfolge, das Ergebnis ist dasselbe
wie nacheinander. Hinter einer langsamen Antwort rücken die nächsten Fragen nach, sobald ein Platz frei wird; viermal
so viele, wie zugleich laufen, sind vorbereitet, mit 8 Aufrufen also 31 hinter der langsamen. Mit einem Tageslimit kann
sich nur verschieben, welche Frage noch am selben Tag drankommt, und nach einem Ausfall kann eine gedrehte Lesung erst im
nächsten Lauf folgen: Sie kommt nach denen dran, die schon vorbereitet sind. Der erste Aufruf einer Aufgabe mit neuem
Modell oder Prompt geht allein hinaus, bis es eine brauchbare Antwort gibt. Einzeln gefragt wird weiter bei Scans am Regal.

**Zu viele Anfragen (HTTP 429):** Wie viele je Minute der Anbieter annimmt, hängt vom Schlüssel ab. Sind es zu viele,
warten alle Aufrufe gemeinsam und fragen noch einmal. Erst wenn `zu_viele_anfragen_geduld_sekunden` lang kein einziger
durchkommt, gilt das Modell als nicht erreichbar. Mehr Aufrufe zugleich machen einen Lauf dann nicht schneller, das kann
nur eine höhere Grenze beim Anbieter.

**Ausfall und Abbruch:** Nach einem Ausfall, auch HTTP 402, beginnt kein Aufruf mehr; was noch läuft, wird abgewartet und
gespeichert. Nur Strg+C wartet nicht: Dann gehen die Antworten verloren, die noch ausstehen, höchstens so viele, wie
gleichzeitig laufen. Fällt der Strom aus, fehlen auch die fertigen hinter einer langsamen und die letzten noch nicht
geschriebenen, mit 8 Aufrufen zugleich höchstens 41. Der nächste Lauf fragt und bezahlt sie noch einmal, je Buchrücken
rund 0,4 Cent.

Mistral Large 4 denkt vor jeder Antwort nach, abschalten lässt sich das nicht. Wie lange (`nachdenken`: `low`, `medium`
oder `high`), steht mit der Version beim Prompt in `prompts/`. Das Nachdenken zählt als Ausgabe und braucht mehr Token
als die Antwort. Steht im Protokoll „abgeschnitten“, ist `ausgabe_token_hoechstens` in `config/ki.toml` zu knapp.

`buch_einordnen` kostet je Buch geschätzt 0,005 US-Dollar (rund 1.500 Eingabe- und 2.000 Ausgabe-Token), höchstens
0,021. Der Text ist in der Länge begrenzt. Bei 3.000 Büchern sind das etwa 16 US-Dollar, nicht gemessen. Ändert sich, was über ein Buch bekannt ist, etwa durch einen Scan,
eine Korrektur oder ein Nachfoto, wird es noch einmal gefragt, und das kostet noch einmal.

Lehnt das Modell eine Anfrage ab, bevor es mit diesem Modell und Prompt je eine brauchbare Antwort gab, wartet diese
Eingabe und die nächste wird gefragt. Sind es zwei verschiedene (`abgelehnte_eingaben_bis_halt`), liegt es vermutlich
an der Form: Die Aufgabe wartet bis zum nächsten Lauf und nichts wird aufgegeben. Danach zählt eine Ablehnung wie jede
unbrauchbare Antwort. Bilder und Ausschnitte, die zuletzt ohne Antwort blieben, fragt der nächste Lauf erst nach den
anderen. Weiterleitungen folgt der Aufruf nie.

Ist beim Anbieter das Ausgabenlimit erreicht oder das Guthaben leer (HTTP 402), wartet der Rest wie bei einem Ausfall,
und der nächste Lauf fragt weiter. Den Grund eines Ausfalls nennt das Protokoll, etwa `HTTP 402`.

## Kataloge

DNB, K10plus, BnF, FantLab und Open Library (`config/kataloge.toml`), in der Reihenfolge der erkannten Sprache, ohne sie nach der
Ländergruppe der ISBN. SBN fehlt: Dort ist nur Z39.50 dokumentiert. Scheitert eine
Abfrage, wird sie höchstens `versuche_je_tag` Mal am Tag wiederholt, bis sie beantwortet ist.

**K10plus** (Verbundkatalog von GBV und SWB, [Schnittstelle](https://wiki.k10plus.de/display/K10PLUS/SRU), Daten unter
CC0) wird für Deutsch nach der DNB gefragt. Die Sätze sind wie dort MARC21, den Leser teilen sich beide (`marc.py`).
Gesucht werden nur Druckausgaben, keine elektronischen Fassungen und Mikroformen, keine Zeitschriften und Aufsätze.

**Ohne ISBN** engt das Erscheinungsjahr von den Seiten die Suche nach Titel und Autor ein, ohne Jahr der Verlag (von den
Seiten oder vom Rücken, ohne Wörter wie „Verlag“). Nicht jeder Katalog kann beides:

| Katalog | Jahr | Verlag |
| --- | --- | --- |
| DNB | `jhr=` | `vlg=` je Wort, sonst `woe=` (alle Felder) |
| K10plus | `pica.jah=` | `pica.vlg=` je Wort, sonst `pica.all=` |
| Open Library | `q=publish_year:` | `publisher=` |
| BnF | nein, dafür der Verlag | `bib.anywhere` |
| FantLab | nein, dafür der Verlag | ein Wort mehr in `q` |

Die Reihenfolge: eingeengt, bei DNB und K10plus dann der Verlag in allen Feldern (dort steht auch eine Marke wie
„rororo“; ein Kürzel wie „dtv“ geht gleich dorthin), dann ohne Einengung. Open Library kommt in allem erst nach den
Katalogen der Sprache. Das gilt für die genaue Suche und für jede weitere Fassung. Ohne gelesenes Jahr und Verlag und mit
ISBN sind die Abfragen die bisherigen.

Nennt kein Treffer der Jahressuche den gelesenen Verlag, wird dieselbe Suche auch ohne Jahr gestellt. Steht der Verlag
dort, ist das Jahr zweifelhaft: Beide Listen gehen an die App, und das Modell wird nicht gefragt. Steht er nirgends,
gilt das Ergebnis der Jahressuche, ersetzt aber keine zweite Lesung.

Unter den Treffern zählen (`core`, `ausgabenvergleich`), der Reihe nach: Autor, Sprache und Band, dann Verlag, Auflage
und Jahr. Beim Verlag gelten Schreibweisen wie „Rowohlt-Taschenbuch-Verl.“ als gleich, ebenso „dtv“ und
„Dt. Taschenbuch-Verl.“ und eine Reihe am Rücken. Was auf keinen Treffer passt, schließt keinen aus. Das Modell sieht
Gelesenes und Treffer. Nichts bestimmt ist, wenn es gegen den Vergleich wählt, wenn die gewählte Ausgabe eine andere
Sprache nennt als die gelesene, oder wenn danach verschiedene Ausgaben mit demselben Titel übrig sind, etwa zwei Auflagen
desselben Verlags ohne gelesenes Jahr. Dieselbe Ausgabe sind Sätze mit gleicher ISBN und gleichem Band, oder ohne zwei ISBN mit Angaben, die sich nicht widersprechen: Ein fehlendes Jahr widerspricht keinem, eine
fehlende Auflage der ersten nicht. Auch wenn das Modell selbst keinen Treffer nennt, bekommt die App die Treffer als
Vorschläge, ebenso bei sicher gelesenem Titel und Autor. Fand erst die eingeengte Suche etwas, das den gelesenen Verlag,
ohne solchen das Jahr, nicht sichtbar nennt, ersetzt es keine zweite Lesung.

Mehrere Sätze mit derselben ISBN, etwa fünf Auflagen eines Taschenbuchs, werden schon vor der Wahl zu einem Eintrag,
sofern Titel und Band gleich sind, mit und ohne gescannte ISBN. Sätze ohne ISBN bleiben einzeln. Es gilt der Satz, der am besten zum
Gelesenen passt; nennen die passenden verschiedene Jahre oder Auflagen, bleibt das Feld leer, und daneben auch das
andere, wenn es nicht alle nennen. Einband, Seiten und Höhe kommen immer nur von diesem einen Satz.

Ein zusammengelegter Eintrag als einziger Treffer macht ein Buch nur sicher, wenn der Katalog nicht mehr nennt, als
die Antwort enthält, oder wenn er die gescannte ISBN trägt.

Eine Berichtigung ändert die Suche nicht und damit auch die Wahl nicht. Ist keine Ausgabe gewählt, steht nach der
Berichtigung nur das Berichtigte und das Gelesene da: keine ISBN, kein Jahr und keine Auflage aus einer Ausgabe, die
niemand gewählt hat.

Höchstzahl der Katalogabfragen für ein deutsches Buch ohne ISBN, wenn nichts Passendes kommt und alle weiteren
Fassungen laufen: ohne Jahr und Verlag 12, nur mit Jahr 24, nur mit Verlag 32, mit beidem 34. Gespeicherte Antworten
werden nie neu gefragt.

**FantLab** (Russisch, [Schnittstelle](https://github.com/FantLab/FantLab-API)) sucht Titel und Autor in einem Feld, auch
in den Namen der Reihen, und liefert die ersten 25 passenden Ausgaben. Die mit ISBN kommen zuerst, denn Hörbücher haben
keine. Die Sprache nennt die Suche nicht, sie bleibt leer. Sehr kurze Wörter zählen dort nicht: Ein Titel nur aus
Anfangsbuchstaben findet andere Bücher desselben Autors, und das Modell soll dann keines wählen.

Findet die genaue Suche nach Titel und Autor in allen befragten Katalogen nichts, folgen höchstens
`fassungen_hoechstens` lockerere (`core`, `suchfassungen`), jede wieder durch die Kataloge: ohne Klammerzusätze,
Bandangabe, Untertitel, zweite Sprache und die Zeichen `*?^`, erst mit dem Nachnamen des ersten Autors, dann ohne
Autor. Wie viele Wörter des Titels dafür etwas sagen müssen, steht unter `[aussagekraft]`; reine Zahlentitel und
sehr kurze Titel werden deshalb nur genau gesucht. Fällt dabei ein Katalog aus, endet die Reihe, und der nächste Lauf macht dort weiter. Was so gefunden wird, gilt nie ohne Wahl und ersetzt
keine zweite Lesung.

**Zwei Wörter als eines:** Steht ein zusammengesetztes Wort am Rücken auf zwei Zeilen, liest das Modell zwei. Ist die
erkannte Sprache Deutsch (die Ländergruppe der ISBN genügt nicht), hat der bereinigte Titel ohne Artikel am Anfang genau
zwei Wörter aus Buchstaben (ein Bindestrich trennt wie ein Leerzeichen) und nennt kein Treffer diesen Titel, folgt eine
weitere Fassung mit beiden Wörtern zusammengeschrieben, mit dem Nachnamen, wenn einer gelesen ist. Wie viele der Wörter
dafür etwas sagen müssen, steht auch hier unter `[aussagekraft]`, mit und ohne Autor verschieden. „Nennt“ ist streng
(`core`, `derselbe_titel`): derselbe Titel ohne Untertitel, Zusätze, Artikel, Leerzeichen und Akzente, und bei
gelesenem Autor derselbe Nachname. Anders als die übrigen Fassungen folgt sie auch, wenn nur ein anderes Buch gefunden
wurde. Bringt sie neue Ausgaben, stehen sie mit den bisherigen zur Wahl, höchstens `treffer_hoechstens`: zuerst die
neuen mit dem gelesenen Titel, dann die bisherigen, dann der Rest. Dem ersten neuen Treffer bleibt immer ein Platz.
Bringt sie nichts Neues, bleiben Vorschläge und Wahltext, wie sie waren. Sie zählt zu `fassungen_hoechstens` und ist die
dritte: Der ausgelieferte Wert 3 lässt alle zu; bei einem kleineren entfällt sie, wenn die erlaubten schon verbraucht
sind.

**Bände:** Nur nach einer lockeren Suche sieht das Modell Untertitel und Bandzählung der Ausgaben (DNB, MARC 245 $b, $n
und $p, nicht in den Tabellen) und ihre Reihe mit Nummer. Nennen Gelesenes und gewählte Ausgabe Bandnummern ohne gemeinsame, gilt
keine Ausgabe (`core`, `bandvergleich`). Als Nummer zählt jede, die das Bereinigen wegwirft, eine nachgestellte und
die aus der Bandzählung; die Nummer in der Reihe nur, wenn die Reihe wie das gelesene Werk heißt. Nennen beide Seiten
den Band ausdrücklich (mit „Band“, „Teil“ und Ähnlichem, als Bandzählung, in der Form der BnF oder in der gleichnamigen
Reihe), zählen nur diese Nummern: „Heinrich VI, 2. Teil“ ist nicht der 1. Teil. Grenzen:

- Nennt eine Ausgabe keine Nummer, entscheidet allein das Modell.
- Open Library hat kein Feld für den Band: Er ist nur bekannt, wenn er im Titel steht.
- Die Form der BnF („Titre. 2, Sous-titre“) ist nur an künstlichen Antworten geprüft.

**Woran man eine Ausgabe erkennt:** Einband (gebunden oder broschiert), Seitenzahl und Höhe stehen nicht in `ausgaben`.
Die Rückmeldungen leiten sie bei jedem Lauf aus den gespeicherten Antworten ab, ohne neue Abfrage: DNB aus MARC 020 $c
(vor dem Doppelpunkt) und $q, 653 „(Produktform)“ und „(VLB-PF)“ sowie 300 $a und $c; BnF aus dem Zusatz hinter der
ISBN und aus `dc:format`; FantLab nur den Einband, aus dem Zusatz hinter dem Namen der Reihe. Open Library liefert mit den abgefragten Feldern nichts davon. Die Wörter für den Einband
stehen je Katalog in `config/kataloge.toml`, die Regeln in `core` (`ausstattung`): Nennen die Angaben zwei Einbände, zwei
Seitenzahlen oder zwei Höhen, bleibt das Feld leer, ebenso bei mehreren Zahlen in einer Seitenangabe. Ein Einband neben
einer fremden, unlesbaren oder gestrichenen ISBN zählt nicht. Nennt ein Satz zwei verschiedene ISBN (10 und 13 Stellen
desselben Buchs sind eine), zählen Produktform, Seitenzahl und Höhe für keine. Die Wahl der Ausgabe sieht nichts davon.
Nennt der Katalog mehr Treffer, als abgerufen oder gezeigt wurden (`numberOfRecords`, bei FantLab `total_found`, bei Open Library auch weitere passende Ausgaben
eines Werks), steht bei unbestätigten Büchern `mehr_ausgaben` in der Rückmeldung, außer eine der Ausgaben hat die
gescannte ISBN. Die Felder der BnF sind nur an künstlichen Antworten geprüft.

## Tests

```sh
uv run --directory pipeline pytest            # ohne Netz und ohne Dienste
uv run --directory pipeline pytest -m dienste # gegen die lokale Testumgebung
```

Modell und Kataloge sind in den Tests nachgestellt (`tests/nachgestellt.py`), die Fotos sind der künstliche Testkasten
aus `lokal/`.
