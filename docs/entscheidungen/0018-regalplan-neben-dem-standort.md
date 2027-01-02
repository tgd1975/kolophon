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
  jüngste.
- Ein Foto schlägt den Plan vor, ein Mensch bestätigt ihn. Ohne Foto lässt er sich von Hand anlegen.

## Verworfen

- **Wohnung und Regal als Felder im Standort:** Der Schlüssel eines Kastens hätte dann vier Teile, in Vertrag, Server,
  Pipeline und App. Ein umbenanntes Zimmer oder ein umgestelltes Regal änderte jedes Buch darin.
- **Plan ganz aus dem Foto, ohne Bestätigung:** Im Versuch an einem Regal mit drei Kästen stimmten die Kästen in drei
  von drei Läufen, vom Aufsatz wussten zwei, und jedes Mal fehlten drei von 19 Fächern.

## Folgen

- Alte Apps und Daten bleiben gültig: Ein Kasten ohne Plan wird gezeigt wie bisher.
- Der Plan kann einen Kasten nennen, in dem noch kein Buch steht. Scannen lässt sich damit in eine leere Sammlung.
- `raum` im Standort bleibt erlaubt; gibt es einen Plan, gilt dessen Zimmer.
- Kennung und Anzeige sind zweierlei: Wird ein Fach später dazwischen eingezogen, stehen die Nummern nicht mehr der Reihe nach.
