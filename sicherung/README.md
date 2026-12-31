# Sicherung: Export und Import einer Sammlung

Schreibt eine Sammlung vollständig in **eine verschlüsselte Datei** und spielt sie in eine leere Umgebung wieder ein.
Das dient der Sicherung und später der Übertragung in die Cloud
([Architektur](../docs/architektur.md#lokale-umgebung)).

- **Nach jedem Erfassungstag sichern**, auf einen eigenen Datenträger, **nicht auf das Synology**.
- **Die Originalfotos in `data/pilot-fotos/` sind nicht dabei.** Die kopierst du selbst.
- **Vor dem ersten echten Kasten die Wiederherstellung einmal ausprobieren** (unten).
- **Das Passwort gut aufheben.** Ohne es ist die Datei nicht mehr lesbar, auch nicht für uns.
- Sicherungen gehören nie ins Repository (`*.gpg` ist ausgeschlossen; in einen Git-Ordner, der es nicht ausschließt,
  schreibt das Werkzeug nicht).

Braucht die laufende [lokale Umgebung](../lokal/README.md) und `gpg` (bei Ubuntu dabei, sonst
`sudo apt install gnupg`).

## Sichern

```sh
uv run --project lokal kolophon-lokal start --umgebung echt
eval "$(uv run --project lokal kolophon-lokal status --umgebung echt --env)"
uv run --project sicherung kolophon-sicherung sichern <sammlung> --ziel /media/<name>/<datenträger>/kolophon
```

Der Zielordner muss schon da sein: So landet nichts am Rechner, wenn der Datenträger nicht eingehängt ist. Die
Datei heißt `<sammlung>-<Zeit in UTC>.sicherung.gpg`. Ihr Inhalt ist verschlüsselt, der Name verrät aber die
Kennung der Sammlung und die Zeit. Vorhandenes wird nie überschrieben, alte Sicherungen löscht das Werkzeug nicht.
Das Passwort wird zweimal gefragt und braucht mindestens 12 Zeichen; gut sind vier bis fünf zufällige Wörter oder
ein Passwortmanager.

`sichern` nennt, wie viele Aufnahmen, Bilder und Ereignisse aus der Datenbank des Servers dabei sind, oder dass der
Server die Sammlung nicht kennt. Am Ende liest es die Datei noch einmal vollständig zurück und gibt ihr erst dann
den Namen. Lässt sich ein Ordner nicht lesen, bricht es ab, statt ohne ihn zu sichern. Passen Tabellen nicht zum
Vertrag, sichert es trotzdem und sagt, dass sich diese Datei mit dem Werkzeug nicht wiederherstellen lässt
(dann nur [ohne das Werkzeug](#ohne-dieses-werkzeug)).

Server und Pipeline dürfen dabei laufen: Die Sicherung wartet auf einen laufenden Lauf, hält den nächsten auf und
sperrt die Datenbank gegen Schreiben. Was der Server in dieser Zeit speichern soll, wartet bis zum Ende; bricht die
App vorher ab, sendet sie es noch einmal.

## Was drin ist

| Drin | Nicht drin |
| --- | --- |
| Originale, Ausschnitte, Thumbnails | Geräteschlüssel, auch nicht ihr Hash |
| `eingang/`, `ereignisse/`, `abgelegt/`, `stand.json` | Mistral-Schlüssel, Token von Spark, Passwort von PostgreSQL |
| alle Tabellen aller Schichten als Parquet | `config/` und `prompts/` (liegen im Repository) |
| die Datenbank des Servers zur Sammlung | andere Sammlungen |
| die Vorlagen des Pilots (`data/<umgebung>/pilot/<sammlung>/`) | der Verlauf (ältere Versionen) der Delta-Tabellen |
| eigene Listen (`besondere.toml`, unten) | deine Originalfotos in `data/pilot-fotos/`: selbst kopieren (gesichert ist die neu geschriebene Fassung ohne Ortsdaten) |

Ein Verzeichnis in der Datei nennt je Eintrag Größe und Prüfsumme, je Tabelle Zeilenzahl, Inhaltsprüfsumme und
Spalten, dazu die Version des Vertrags und den Commit des Programms.

### Eigene Listen (`besondere.toml`)

Die eigenen Themen, Orte und Namen liegen nur bei dir (`data/besondere.toml` oder `KOLOPHON_BESONDERE`), nicht im
Repository. Deshalb gilt:

- **Sie sind in jeder Sicherung jeder Sammlung**, verschlüsselt wie alles andere. Wer die Datei und das Passwort hat,
  kann sie lesen.
- `sichern` sagt, ob sie dabei sind, `pruefen` ebenfalls.
- Beim Wiederherstellen entsteht die Datei dort, wo keine liegt. Eine gleiche bleibt, wie sie ist. Eine **abweichende
  wird nie überschrieben**: Dann bricht das Werkzeug ab, bevor es etwas schreibt; die Datei vorher beiseitelegen.
  Bei mehreren Sicherungen gilt die Fassung der jüngsten.
- Danach die Umgebungszeilen neu holen (`kolophon-lokal status --env`), damit die Pipeline die Datei liest.

## Prüfen

```sh
uv run --project sicherung kolophon-sicherung pruefen <datei> ...
```

Entschlüsselt und prüft alles, schreibt nichts und braucht keine Dienste.

## Wiederherstellen

```sh
uv run --project sicherung kolophon-sicherung wiederherstellen <datei> ...
```

- **Nur in eine leere Umgebung:** keine Dateien unter den Bildern und in `pilot/`, keine Tabelle im Katalog, keine
  Zeile in der Datenbank. Bei mehreren Sammlungen alle Dateien im selben Aufruf angeben; sie brauchen dasselbe
  Passwort.
- Zuerst wird jede Datei vollständig geprüft. Falsches Passwort, beschädigte oder gekürzte Datei, Spalten, die
  nicht zum Vertrag passen, und Zielorte, an denen nicht geschrieben werden kann, brechen ab, **bevor etwas
  geschrieben ist**. Bei abweichenden Spalten nennt die Meldung den Commit, mit dem gesichert wurde; mit diesem
  Stand geht es. Passten die Tabellen schon beim Sichern nicht, hilft auch dieser Stand nicht.
- **Älteres Schema:** Fehlen der Sicherung nur freiwillige Spalten (gesichert vor `kolophon-pipeline anpassen`), passt
  sie. Die Tabellen entstehen mit allen Spalten des Vertrags, die fehlenden bleiben leer, das Werkzeug nennt sie;
  `anpassen` hat danach nichts mehr zu tun. Fehlt eine Pflichtspalte, ist eine Spalte unbekannt oder von anderem Typ,
  oder kennt der Vertrag eine Tabelle nicht, bricht der Import ab.
- Tabellen, die der Sicherung ganz fehlen, entstehen leer.
- Die Datenbank kommt zuletzt, in einer Transaktion. Bricht es vorher ab, kennt der Server die Sammlung nicht, und
  die Pipeline verweigert jeden Lauf (Marke `.wiederherstellung-laeuft` im Ordner der Sammlung). Dann eine neue,
  leere Umgebung nehmen; das Werkzeug löscht nichts. Meldet es dagegen „Eingespielt und geprüft ist alles, nur die
  Marke ließ sich nicht entfernen“, fehlt nichts: die genannte Datei von Hand löschen.
- Eingespielte Dateien sind nur für dich lesbar.
- **Verschiedene Stände der Datenbank:** Mehrere Dateien müssen aus demselben Stand stammen. Nach einer Migration
  deshalb alle Sammlungen neu sichern. Liegen nur noch ältere und neuere Sicherungen vor: die ältere allein in eine
  leere Umgebung wiederherstellen, dort `kolophon-sicherung migrieren` aufrufen, die Sammlung neu sichern und dann
  alle zusammen in eine weitere leere Umgebung wiederherstellen.
- Danach **neue Geräteschlüssel** anlegen (`kolophon-server schluessel-erzeugen`) und in die App eintragen. Sonst
  merkt die App nichts: Kennungen, Änderungsnummern und `datenbestand` bleiben.

### Im Ernstfall: den echten Bestand wiederherstellen

Ist der echte Bestand beschädigt, entsteht er neu neben dem alten. **Der alte Ordner wird umbenannt, nie
gelöscht:** Vielleicht lässt sich daraus noch etwas holen. Im Haupt-Ordner:

```sh
uv run --project lokal kolophon-lokal stop --umgebung echt
mv data/echt "data/echt-alt-$(date +%F-%H%M)"
uv run --project lokal kolophon-lokal start --umgebung echt
eval "$(uv run --project lokal kolophon-lokal status --umgebung echt --env)"
uv run --project sicherung kolophon-sicherung wiederherstellen <datei> ...   # je Sammlung die jüngste
eval "$(uv run --project lokal kolophon-lokal status --umgebung echt --env)"  # nochmals, wegen besondere.toml
uv run --project server kolophon-server schluessel-erzeugen <sammlung> --name "<Gerät>"
```

- Vorher nicht `kolophon-server migrieren` aufrufen und keine Sammlung anlegen: Die Umgebung muss leer sein.
- Weicht `data/besondere.toml` von der Sicherung ab, bricht der Import ab; die Datei dann umbenennen.
- Der umbenannte Ordner läuft nur unter seinem alten Namen wieder, weil Unity Catalog volle Pfade speichert.
- `data/pilot-fotos/` bleibt liegen; ist auch das verloren, aus deiner Kopie zurücklegen.

### Ausprobieren, ohne den echten Bestand anzufassen

In einem **neuen Terminal**, mit einem eigenen, leeren Datenordner:

```sh
uv run --project lokal kolophon-lokal stop                                  # die Testumgebung, falls sie läuft
uv run --project lokal kolophon-lokal start --wurzel ~/kolophon-probe
eval "$(uv run --project lokal kolophon-lokal status --wurzel ~/kolophon-probe --env)"
uv run --project sicherung kolophon-sicherung wiederherstellen <datei>
uv run --project lokal kolophon-lokal stop --wurzel ~/kolophon-probe
```

Meldet der letzte Schritt der Wiederherstellung „Wiederhergestellt“, sind Zeilenzahl und Inhalt jeder Tabelle
geprüft. Den Ordner `~/kolophon-probe` kannst du danach wegwerfen; er enthält den Bestand unverschlüsselt.

## Migration der Datenbank

Liegen Aufnahmen oder Ereignisse vor, verweigert `kolophon-server migrieren` eine anstehende Migration. Stattdessen:

```sh
uv run --project sicherung kolophon-sicherung migrieren --ziel <ordner>
```

Sichert zuerst jede Sammlung des Servers (geprüft) und migriert dann, ohne dass dazwischen etwas geschrieben werden
kann.

## Ohne dieses Werkzeug

Die Datei ist gewöhnliches OpenPGP (AES-256) um ein `tar`:

```sh
gpg --no-options --no-symkey-cache --decrypt <datei> | tar -x -C <leerer Ordner>
```

`--no-symkey-cache` verhindert, dass sich `gpg` das Passwort merkt. Der Zielordner darf **in keinem Git-Ordner**
liegen: Dort stehen danach Bilder und Bestand unverschlüsselt.

## Tests

```sh
uv run --directory sicherung pytest              # ohne Dienste
uv run --directory sicherung pytest -m dienste   # startet und stoppt die Testumgebung selbst, einige Minuten
```

Die Dienste-Tests brauchen eine gestoppte Testumgebung und legen zwei eigene Umgebungen unter
`~/.cache/kolophon/sicherung-tests/` an.
