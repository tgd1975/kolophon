# Scan-Karton

Ein umgedrehter Karton als Gestell für die Logitech StreamCam, um ISBN und Strichcodes zu scannen. Die Kamera schaut von
unten durch ein Fenster, das Buch liegt mit der Rückseite nach unten darauf und lässt sich frei verschieben. So bleibt der
Abstand immer 120 mm, und die Schärfe muss nur einmal eingestellt werden. Im Bild sind 160 × 80 mm vom Buch.

![Fertiger Scan-Karton mit leuchtendem Fenster, vorne die Gegenstreifen und das Drehpoti](../docs/bilder/scan-karton/karton-gebaut.webp)

Auf den Fotos sitzt das Drehpoti noch ohne die beiden Scheiben aus Schritt 5 direkt in der Pappe, und die Fensterkante
[zu den LEDs](#fensterkante-nachschneiden) ist noch nicht schräg.

Alles zusammen zum Ausdrucken: [scan-karton.pdf](scan-karton.pdf)

![Schnitte und Maße zum Anzeichnen](karton.svg)

**Stand:** gebaut. Die Kamera ist gemessen, die Helligkeit aus Datenblattwerten gerechnet.

## Teile

- Karton, innen 350 × 250 × 205 mm, zweiwellige Pappe (gerechnet mit 7 mm)
- Druckteile aus [scan-karton.3mf](scan-karton.3mf), siehe unten
- 8 Schrauben M3 × 20 mit Muttern für die Wände, 8 Beilagscheiben M3 für die Langlöcher
- 4 Schrauben M3 × 8 mit flachem Kopf für die Platine
- Leuchtleiste mit 10 LEDs und Drehpoti für die Helligkeit, selbst gelötet: [licht/LOETEN.md](licht/LOETEN.md)
- USB-C-Kabel für die Leuchtleiste

## Drucken

[scan-karton.3mf](scan-karton.3mf) in Bambu Studio öffnen. Eingestellt sind P1P mit 0,4-mm-Düse, PLA Basic,
0,28 mm Schichthöhe, 10 % Füllung, keine Stützen. Die Einstellungen stammen aus den Profilen von Bambu Studio.

| Platte | Teile | Zeit | Filament |
|---|---|---:|---:|
| Kamera | Köcher, 2 Gegenstreifen, Abstandshalter | 1 h 10 min | 42 g |
| Licht | Halter, 2 Gegenstreifen, 2 Scheiben für das Drehpoti | 1 h 10 min | 35 g |

Ansichten und Erklärung aller Teile: [TEILE.md](TEILE.md). Die einzelnen STL-Dateien liegen in [stl/](stl/), schon so
gedreht, wie sie gedruckt werden.

## Bauen

Alles wird im offenen Karton gebaut, der verklebte Boden ist dabei unten. Umgedreht wird erst am Schluss. „Falz“ heißt die
Kante am offenen Rand, an der die Laschen umklappen.

1. Nach der Zeichnung innen anzeichnen und ausschneiden: am Boden das Fenster 160 × 80 mm an einer langen Wand. Seine
   lange Kante zur Vorderwand, wo die LEDs hinkommen, gleich [schräg nachschneiden](#fensterkante-nachschneiden): Auf der
   Auflage bleibt das Fenster 160 × 80 mm, innen wird es zu den LEDs hin 10 mm weiter. Dafür den leeren Karton kurz
   umdrehen, dort nur die Punkte 3 bis 5 machen und ihn wieder zurückdrehen. An beiden langen Wänden je vier Löcher für M3
   stechen.
2. Abstandshalter an der Kamerawand in der Mitte an den Falz halten, das Kabelloch durch seinen Ausschnitt anzeichnen und
   ausschneiden.
3. Leuchtleiste am Tisch auf den Lichthalter schrauben: das Brett auf die schrägen Rippen legen, Reihe A an der
   Rückenplatte, und durch die vier Ecklöcher festschrauben. Die Schrauben schneiden ihr Gewinde selbst in den Kunststoff,
   nur handfest anziehen.
4. Lichthalter an die Vorderwand schrauben, **der dicke Fuß der Rippen zum offenen Rand**, bündig mit dem Falz. Die schmalen
   Enden der Rippen zeigen zum Kartonboden. In jedem Langloch sitzen zwei Schrauben, unter jeder eine Beilagscheibe. Außen
   kommen oben und unten je ein Gegenstreifen hin, die Muttern liegen in seinen Taschen. Erst jetzt das USB-Kabel anstecken,
   sonst steht der Stecker dem Schraubendreher im Weg.
5. Drehpoti neben dem Lichthalter in die Vorderwand setzen, auf der Seite ohne USB-Buchse. Die Zeichnung zeigt einen Vorschlag,
   die Stelle ist frei, solange die Drähte bis zur Leuchtleiste reichen ([Bild](TEILE.md#drehpoti)).
   - Ein Loch mit 20 mm in die Pappe schneiden.
   - Die Achse des Potis am Tisch von hinten durch die innere Scheibe stecken, sodass der Nippel in der Aussparung sitzt. Die
     Scheibe mit der Mutter des Potis festschrauben.
   - Diese Scheibe innen mittig über das Loch kleben, Mutter und Nippel liegen im Loch. Außen die zweite Scheibe daraufkleben.
   - Die Drähte auf die Stiftleiste der Leuchtleiste stecken: **Schwarz auf P15, Weiß auf Q15, Grau auf R15.** P15 ist der
     Stift, der den LEDs am nächsten ist. Schwarz ist hier Plus.
6. Köcher an die Kamerawand schrauben, die offene Seite zum Kartonboden, außen oben und unten je ein Gegenstreifen mit
   Muttern. In jedem Langloch sitzen zwei Schrauben, unter jeder eine Beilagscheibe. Der Abstandshalter zwischen Falz und Köcher
   gibt dabei die Höhe vor, danach kommt er heraus.
7. USB-Kabel der LEDs durchs Kabelloch führen, Karton umdrehen. Das Kabel der Kamera von oben durchs Fenster und durchs
   Kabelloch hinaus, die Kamera ohne Halterung mit der Linse nach oben in den Köcher stellen, **die breite Seite (58 mm)
   entlang der Kamerawand**.
8. Buch auflegen und das Bild ansehen. Wird es nicht scharf, den Karton auf die Seite legen und den Köcher verschieben
   (± 5 mm): Die Linse soll 120 mm unter dem Buch sitzen. Danach den Karton wieder hinstellen, das Buch auflegen und im
   Programm „Neu scharfstellen“ antippen. Passt es, unten zuklappen. Die Helligkeit stellst du außen am Drehpoti ein.

Von oben durchs Fenster sieht es dann so aus, im Bild unten die Kamera im Köcher, oben die Leuchtleiste an der
Vorderwand. Das gefaltete Papier zwischen Kamera und Köcher ist ein Behelf und in der Anleitung nicht vorgesehen:

![Blick durchs Fenster auf Kamera und eingeschaltete Leuchtleiste](../docs/bilder/scan-karton/blick-durchs-fenster.webp)

Fotos der eingebauten Teile stehen in [TEILE.md](TEILE.md), die der Leuchtleiste in [licht/LOETEN.md](licht/LOETEN.md#fertig).

## Fensterkante nachschneiden

Die lange Fensterkante zu den LEDs gehört schräg, sonst wirft sie einen Schatten aufs Buch (in der Zeichnung als
Einzelheit). Bei einem fertigen Karton geht das in ein paar Minuten, er bleibt dabei zusammen. Du brauchst nur ein
Stanleymesser mit frischer Klinge, rund 3 cm ausgefahren.

1. Durchs Fenster ein Blatt Papier über die Kamera legen, es fängt Keil und Krümel auf.
2. Von oben schneiden, also von der Auflage her durchs Fenster, und nur an der langen Kante zur Vorderwand, wo außen das
   Drehpoti sitzt.
3. Die Klinge genau an der oberen Kante ansetzen, die Spitze nach unten zu den LEDs, und flach halten: rund 35° zur
   Auflage. Lieber flacher als steiler, über 45° wird es knapp. Die freie Hand hält den Karton außen, nie durchs Fenster
   unter die Kante und nie vor die Klinge: Innen ragt die Spitze ungesehen heraus.
4. In mehreren leichten Zügen über die ganzen 160 mm ziehen, bis ein Keil abfällt. Was an den Ecken noch hält, mit der
   Spitze durchtrennen. Innen ist die Öffnung dort dann rund 10 mm weiter als oben.
5. Bei einem üblichen Faltkarton liegen an den beiden Enden der Kante, je rund 3 cm, zwei Lagen übereinander, weil dort
   die innere Klappe der Schmalseite darunter liegt. Im selben Winkel durch beide schneiden, innen sind es dort rund 20 mm.
6. Das Papier samt Krümeln herausziehen, die LEDs einschalten, ein weißes Blatt auflegen und das Bild ansehen: Zu den
   LEDs hin darf kein dunkler Streifen mehr sein.

Dabei nicht verletzen:

- **Die obere Kante:** Auf der Auflage bleibt das Fenster 160 × 80 mm, sonst fehlt dem Buch Auflage.
- **Die anderen drei Kanten:** Sie bleiben gerade.
- **Die Klebenaht in der Mitte des Bodens:** Sie liegt 40 mm hinter der Kante, der Schnitt bleibt weit davor.

Hängt Klebeband über die Kante, mitschneiden, sonst wirft es selbst Schatten.

## Warum so

- **Kein Anschlag:** Die ISBN steht an vielen verschiedenen Stellen, das Buch muss frei beweglich sein.
- **Kamera an der langen Wand:** Die Klebenaht des Bodens bleibt ganz, und links und rechts vom Fenster bleibt genug Pappe.
- **Licht unten an der Gegenwand:** Die LEDs sitzen tiefer als die Linse, leuchten also nicht hinein. Ihr Spiegelbild auf
  glänzenden Umschlägen liegt rund 30 mm außerhalb des Fensters. Gerechnet sind voll aufgedreht rund 60 bis 175 Lux im
  Fenster.
- **Schräge Fensterkante zu den LEDs:** Gerade geschnitten, wirft die 7 mm starke Pappe dort einen 6 mm breiten Schatten
  aufs Buch, oft auf Strichcode und ISBN. Ist die Öffnung innen 10 mm weiter, steht die Kante dem Licht nicht mehr im Weg,
  und oben ändert sich nichts. Die anderen drei Kanten verdecken nichts: Die zur Kamera liegt dem Licht gegenüber, und
  links und rechts sitzen die LEDs weiter innen als die Fensterkanten.

## Ändern

Die Maße stehen in den Skripten, daraus entstehen Druckteile, Zeichnungen, Druckprojekt und PDF. Sie prüfen
selbst, ob alles Platz hat. Aus dem Hauptordner des Projekts:

```bash
for s in halter koecher kleinteile platine loetbilder zeichne druckprojekt ansichten pdf; do uv run --script gestell/$s.py 2>&1 | cat; done
```

`druckprojekt.py` braucht die Profile von Bambu Studio (Flatpak); mit `--slicen` slict es beide Platten zur Probe.
Das prüft nur die Kommandozeile. Die Oberfläche von Bambu Studio ist strenger: die neue Datei dort einmal öffnen.
`scan-karton.3mf` nur so erzeugen und nicht aus Bambu Studio gespeichert einchecken, sonst können persönliche Angaben
hineinkommen, die kein Hook erkennt.

`platine.py` schreibt den Lötplan als Daten, `loetbilder.py` zeichnet daraus die Bilder je Lötschritt. Nach einer Änderung in
`gestell/licht/` `edakit check`, `edakit sim` und `edakit perfboard` zum Prüfen ausführen, dann `edakit schematic draw` und
`platine.py --schaltplan` für den Schaltplan. Nach jeder Änderung an Texten oder Bildern `pdf.py` noch einmal laufen lassen,
es braucht Google Chrome.

Die Fotos liegen in `docs/bilder/scan-karton/`, weil `.gitignore` Fotos nur dort zulässt. Neue vorher ansehen und zuschneiden:
Paketaufkleber, Bildschirme und der Raum dahinter gehören nicht ins Repository. Metadaten entfernen.
