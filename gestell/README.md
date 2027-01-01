# Scan-Karton

Ein umgedrehter Karton als Gestell für die Logitech StreamCam, um ISBN und Strichcodes zu scannen. Die Kamera schaut von
unten durch ein Fenster, das Buch liegt mit der Rückseite nach unten darauf und lässt sich frei verschieben. So bleibt der
Abstand immer 120 mm, und die Schärfe muss nur einmal eingestellt werden. Im Bild sind 160 × 80 mm vom Buch.

Alles zusammen zum Ausdrucken: [scan-karton.pdf](scan-karton.pdf)

![Schnitte und Maße zum Anzeichnen](karton.svg)

**Stand:** entworfen und am Modell geprüft, noch nicht gebaut. Die Kamera ist gemessen, die Helligkeit aus Datenblattwerten
gerechnet.

## Teile

- Karton, innen 350 × 250 × 205 mm, zweiwellige Pappe (gerechnet mit 7 mm)
- Druckteile aus [scan-karton.3mf](scan-karton.3mf), siehe unten
- 8 Schrauben M3 × 20 mit Muttern für die Wände, 8 Beilagscheiben M3 für die Langlöcher
- 4 Schrauben M3 × 8 mit flachem Kopf für die Platine
- Leuchtleiste mit 10 LEDs und Trimmpoti für die Helligkeit, selbst gelötet: [licht/LOETEN.md](licht/LOETEN.md)
- USB-C-Kabel für die Leuchtleiste

## Drucken

[scan-karton.3mf](scan-karton.3mf) in Bambu Studio öffnen. Eingestellt sind P1P mit 0,4-mm-Düse, PLA Basic,
0,28 mm Schichthöhe, 10 % Füllung, keine Stützen. Die Einstellungen stammen aus den Profilen von Bambu Studio.

| Platte | Teile | Zeit | Filament |
|---|---|---:|---:|
| Kamera | Köcher, 2 Gegenstreifen, Abstandshalter | 1 h 10 min | 42 g |
| Licht | Halter, 2 Gegenstreifen, 2 Scheiben für ein Drehpoti | 1 h 10 min | 36 g |

Ansichten und Erklärung aller Teile: [TEILE.md](TEILE.md). Die einzelnen STL-Dateien liegen in [stl/](stl/), schon so
gedreht, wie sie gedruckt werden.

## Bauen

Alles wird im offenen Karton gebaut, der verklebte Boden ist dabei unten. Umgedreht wird erst am Schluss. „Falz“ heißt die
Kante am offenen Rand, an der die Laschen umklappen.

1. Nach der Zeichnung innen anzeichnen und ausschneiden: am Boden das Fenster 160 × 80 mm an einer langen Wand. An beiden
   langen Wänden je vier Löcher für M3 stechen.
2. Abstandshalter an der Kamerawand in der Mitte an den Falz halten, das Kabelloch durch seinen Ausschnitt anzeichnen und
   ausschneiden.
3. Leuchtleiste am Tisch auf den Lichthalter schrauben: das Brett auf die schrägen Rippen legen, Reihe A an der
   Rückenplatte, und durch die vier Ecklöcher festschrauben. Die Schrauben schneiden ihr Gewinde selbst in den Kunststoff,
   nur handfest anziehen.
4. Lichthalter an die Vorderwand schrauben, **der dicke Fuß der Rippen zum offenen Rand**, bündig mit dem Falz. Die schmalen
   Enden der Rippen zeigen zum Kartonboden. In jedem Langloch sitzen zwei Schrauben, unter jeder eine Beilagscheibe. Außen
   kommen oben und unten je ein Gegenstreifen hin, die Muttern liegen in seinen Taschen. Erst jetzt das USB-Kabel anstecken,
   sonst steht der Stecker dem Schraubendreher im Weg.
5. Köcher an die Kamerawand schrauben, die offene Seite zum Kartonboden, außen oben und unten je ein Gegenstreifen mit
   Muttern. In jedem Langloch sitzen zwei Schrauben, unter jeder eine Beilagscheibe. Der Abstandshalter zwischen Falz und Köcher
   gibt dabei die Höhe vor, danach kommt er heraus.
6. USB-Kabel der LEDs durchs Kabelloch führen, Karton umdrehen. Das Kabel der Kamera von oben durchs Fenster und durchs
   Kabelloch hinaus, die Kamera ohne Halterung mit der Linse nach oben in den Köcher stellen, **die breite Seite (58 mm)
   entlang der Kamerawand**.
7. Buch auflegen und das Bild ansehen. Wird es nicht scharf, den Karton auf die Seite legen und den Köcher verschieben
   (± 5 mm). Die Linse soll 120 mm unter dem Buch sitzen. Dabei auch die Helligkeit am
   Trimmpoti einstellen, erst dann unten zuklappen.

## Warum so

- **Kein Anschlag:** Die ISBN steht an vielen verschiedenen Stellen, das Buch muss frei beweglich sein.
- **Kamera an der langen Wand:** Die Klebenaht des Bodens bleibt ganz, und links und rechts vom Fenster bleibt genug Pappe.
- **Licht unten an der Gegenwand:** Die LEDs sitzen tiefer als die Linse, leuchten also nicht hinein. Ihr Spiegelbild auf
  glänzenden Umschlägen liegt knapp 30 mm außerhalb des Fensters. Gerechnet sind voll aufgedreht rund 70 bis 210 Lux im
  Fenster, an der Kante zu den LEDs wirft die Pappe einen schmalen Schatten.

## Ändern

Die Maße stehen in den Skripten, daraus entstehen Druckteile, Zeichnungen, Druckprojekt und PDF. Aus dem Hauptordner des Projekts:

```bash
for s in halter koecher kleinteile platine zeichne druckprojekt ansichten pdf; do uv run --script gestell/$s.py 2>&1 | cat; done
```

`druckprojekt.py` braucht die Profile von Bambu Studio (Flatpak); mit `--slicen` slict es beide Platten zur Probe.
Das prüft nur die Kommandozeile. Die Oberfläche von Bambu Studio ist strenger: die neue Datei dort einmal öffnen.
`scan-karton.3mf` nur so erzeugen und nicht aus Bambu Studio gespeichert einchecken: Dabei können persönliche Angaben
hineinkommen, die kein Hook erkennt.

`platine.py` schreibt nur den Lötplan als Daten. Für die Bilder danach in `gestell/licht/` `edakit perfboard` und
`edakit schematic draw` ausführen und `platine.py --bilder` starten: Es übernimmt den Schaltplan und die Lötbilder, diese mit
der Beschriftung, die auf dem Lochbrett steht. Nach jeder Änderung
an Texten oder Bildern `pdf.py` noch einmal laufen lassen, es braucht Google Chrome.

Die Skripte prüfen selbst, ob Kamera, Platine und Lötstellen Platz haben und ob alle Teile auf dem Druckbett liegen.
