# Scan-Karton

Ein umgedrehter Karton als Gestell für die Logitech StreamCam, um ISBN und Strichcodes zu scannen. Die Kamera schaut von
unten durch ein Fenster, das Buch liegt mit der Rückseite nach unten darauf und lässt sich frei verschieben. So bleibt der
Abstand immer 120 mm, und die Schärfe muss nur einmal eingestellt werden. Im Bild sind 160 × 80 mm vom Buch.

![Schnitte und Maße zum Anzeichnen](karton.svg)

**Stand:** entworfen und am Modell geprüft, noch nicht gebaut. Die Kamera ist gemessen, die Helligkeit aus Datenblattwerten
gerechnet.

## Teile

- Karton, innen 350 × 250 × 205 mm, zweiwellige Pappe (gerechnet mit 7 mm)
- Druckteile aus [scan-karton.3mf](scan-karton.3mf), siehe unten
- 8 Schrauben M4 × 20 mit Muttern für die Wände, 2 Schrauben M4 × 12 zum Klemmen der Platine, 6 Beilagscheiben
  M4 (4 für die Langlöcher, 2 für die Platine)
- Leuchtleiste mit 10 LEDs, selbst gelötet: [licht/LOETEN.md](licht/LOETEN.md)
- USB-C-Kabel für die Leuchtleiste

## Drucken

[scan-karton.3mf](scan-karton.3mf) in Bambu Studio öffnen. Eingestellt sind P1P mit 0,4-mm-Düse, PLA Basic,
0,28 mm Schichthöhe, 10 % Füllung, keine Stützen. Die Einstellungen stammen aus den Profilen von Bambu Studio.

| Platte | Teile | Zeit | Filament |
|---|---|---:|---:|
| Kamera | Köcher, Gegenstreifen, Abstandshalter | 1 h 20 min | 51 g |
| Licht | Halter, 2 Gegenstreifen | 1 h 16 min | 49 g |

Die einzelnen STL-Dateien liegen in [stl/](stl/), schon so gedreht, wie sie gedruckt werden.

## Bauen

Alles wird im offenen Karton gebaut, der verklebte Boden ist dabei unten. Umgedreht wird erst am Schluss. „Falz“ heißt die
Kante am offenen Rand, an der die Laschen umklappen.

1. Nach der Zeichnung innen anzeichnen und ausschneiden: am Boden das Fenster 160 × 80 mm an einer langen Wand. An beiden
   langen Wänden je vier Löcher für M4 stechen.
2. Abstandshalter an der Kamerawand in der Mitte an den Falz halten, das Kabelloch durch seinen Ausschnitt anzeichnen und
   ausschneiden.
3. Leuchtleiste am Tisch in den Lichthalter klemmen: Der Halter steht so, dass die Leiste unten ist. Platine daraufstellen,
   Reihe A oben. Links und rechts daneben je eine Schraube M4 × 12 mit Beilagscheibe eindrehen, die Scheibe klemmt den Rand.
   Die Schrauben schneiden ihr Gewinde selbst in den Kunststoff, nur handfest anziehen.
4. Lichthalter an die Vorderwand schrauben, **die Leiste zum offenen Rand**, bündig mit dem Falz. Außen kommen oben und
   unten je ein Gegenstreifen hin, die Muttern liegen in seinen Taschen. Erst jetzt das USB-Kabel anstecken, sonst steht
   der Stecker dem Schraubendreher im Weg.
5. Köcher an die Kamerawand schrauben, die offene Seite zum Kartonboden, außen der dritte Gegenstreifen mit Muttern. Die
   Schrauben sitzen in der Mitte der Langlöcher, unter jeder eine Beilagscheibe. Der Abstandshalter zwischen Falz und Köcher
   gibt dabei die Höhe vor, danach kommt er heraus.
6. USB-Kabel der LEDs durchs Kabelloch führen, Karton umdrehen. Das Kabel der Kamera von oben durchs Fenster und durchs
   Kabelloch hinaus, die Kamera ohne Halterung mit der Linse nach oben in den Köcher stellen, **die breite Seite (58 mm)
   entlang der Kamerawand**.
7. Buch auflegen und das Bild ansehen. Wird es nicht scharf, den Karton auf die Seite legen und den Köcher verschieben
   (± 15 mm). Die Linse soll 120 mm unter dem Buch sitzen. Erst dann unten zuklappen.

## Warum so

- **Kein Anschlag:** Die ISBN steht an vielen verschiedenen Stellen, das Buch muss frei beweglich sein.
- **Kamera an der langen Wand:** Die Klebenaht des Bodens bleibt ganz, und links und rechts vom Fenster bleibt genug Pappe.
- **Licht unten an der Gegenwand:** Die LEDs sitzen tiefer als die Linse, leuchten also nicht hinein. Ihr Spiegelbild auf
  glänzenden Umschlägen liegt knapp 30 mm außerhalb des Fensters. Gerechnet sind rund 130 bis 400 Lux im
  Fenster, an der Kante zu den LEDs wirft die Pappe einen schmalen Schatten.

## Ändern

Die Maße stehen in den Skripten, daraus entstehen Druckteile, Zeichnung und Druckprojekt. Aus dem Hauptordner des Projekts:

```bash
for s in halter koecher kleinteile platine zeichne druckprojekt; do uv run --script gestell/$s.py 2>&1 | cat; done
```

`druckprojekt.py` braucht die Profile von Bambu Studio (Flatpak); mit `--slicen` slict es beide Platten zur Probe.
`scan-karton.3mf` nur so erzeugen und nicht aus Bambu Studio gespeichert einchecken: Dabei können persönliche Angaben
hineinkommen, die kein Hook erkennt.

`platine.py` schreibt nur den Lötplan als Daten. Für die zwei Bilder danach `edakit perfboard` in `gestell/licht/` ausführen
und `platine.py --bilder` starten: Es übernimmt sie mit der Beschriftung, die auf dem Lochbrett steht.

Die Skripte prüfen selbst, ob Kamera, Platine und Lötstellen Platz haben und ob alle Teile auf dem Druckbett liegen.
