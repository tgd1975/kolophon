# 0018: Der Regalplan sagt, wo ein Kasten steht

**Status:** angenommen

## Ausgangslage

Standorte sollen hierarchisch sein: Wohnung, Zimmer, Regal, Kasten (etwa ein Billy), Fach. Ein Regal ist eine Einheit
aus mehreren Kästen neben- und übereinander. Der Vertrag kennt Raum, Kasten, Boden, Reihe und Platz. Server, Pipeline
und Apps rechnen überall mit einer Kastenkennung, die je Sammlung eindeutig ist.

## Entscheidung

- Der Standort eines Buchs bleibt, wie er ist: Kasten, Boden, Reihe, Platz. Der Boden ist das Fach.
- Ein eigener **Regalplan** je Sammlung sagt, welche Kästen zu welchem Regal gehören und in welchem Zimmer welcher
  Wohnung es steht. Angezeigt wird der ganze Weg, gespeichert nur die Kennung.
- Im Regal heißen die Kästen A, B, C …, ihre Kennung in der Sammlung setzt sich aus Regal und Buchstabe zusammen, etwa
  `R1-B`. Die Fächer heißen von oben B1, B2 …, angezeigt als Fach 1, Fach 2 …; was oben auf dem Kasten steht, hat den
  Boden `OBEN`.
- Ein Aufsatz gehört zu seinem Kasten, seine Fächer zählen mit. Ein daraufgestellter Kasten ist ein eigener.
- Vergebene Kennungen bleiben. Ein späterer Kasten oder ein späteres Fach bekommt die nächste freie.
- Der Plan ändert sich über Ereignisse wie alles andere ([0005](0005-aenderungen-als-ereignisse.md)), je Regal gilt das
  jüngste. Ein Ereignis ersetzt das ganze Regal. Für Bücher will 0005 die jüngste Änderung je Feld; beim Regal genügt
  das Ganze, weil Regale selten und an einer Stelle geändert werden.
- Der Server rechnet den Plan aus seinen eigenen angenommenen Ereignissen, mit der Funktion aus `core/`. Das ist eine
  Ausnahme von [0015](0015-uebergabe-ueber-dateien.md): So ist der Plan sofort da, auch in einer leeren Sammlung.
- Ein Foto schlägt den Plan vor, ein Mensch bestätigt ihn. Ohne Foto lässt er sich von Hand anlegen.

## Verworfen

- **Wohnung und Regal als Felder im Standort:** Der Schlüssel eines Kastens hätte dann vier Teile, in Vertrag, Server,
  Pipeline und App. Ein umbenanntes Zimmer oder ein umgestelltes Regal änderte jedes Buch darin.
- **Plan als Tabelle der Pipeline:** Er erschiene erst nach einem Lauf, in Databricks nach der Startzeit eines Jobs.
- **Plan ganz aus dem Foto, ohne Bestätigung:** Im Versuch an einem Regal fehlten jedes Mal einige Fächer.

## Folgen

- Alte Apps und Daten bleiben gültig: Ein Kasten ohne Plan wird gezeigt wie bisher.
- Der Plan kann einen Kasten nennen, in dem noch kein Buch steht. Scannen lässt sich damit in eine leere Sammlung.
- `raum` im Standort bleibt erlaubt; gibt es einen Plan, zeigt die Anzeige dessen Zimmer.
- Kennung und Anzeige sind zweierlei: Wird ein Fach später dazwischen eingezogen, stehen die Nummern nicht mehr der Reihe nach.
- Das Synology erreicht `GET /v1/shelves` nicht. Dafür schreibt später die Pipeline einen Eintrag in `aenderungen`; das
  Plugin bekommt keine Fachlogik.
- Bei Kastenaufnahmen ohne Etikett zählt die Pipeline nur Reihen mit Büchern und kennt `OBEN` nicht: Leere Fächer und
  Bücher obenauf verschieben dort die Nummern. Folgeschritt
  [#74](https://github.com/tgd1975/kolophon/issues/74).
