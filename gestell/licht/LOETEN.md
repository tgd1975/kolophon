# Leuchtleiste löten

Noch nicht gebaut. Schaltung und Lötplan kommen aus [edakit](https://github.com/tgd1975/edakit) und sind dort geprüft:
Schaltplan, Simulation von 4,75 bis 5,5 V und Lochraster ohne Fehler. `edakit perfboard` schreibt dazu eine Liste aller
Drähte mit Längen nach `build/`.

## Teile

| Menge | Teil | Hinweis |
|---:|---|---|
| 10 | LED weiß 3 mm, XL-304UWC | klar, 30°, LCSC C2895459 |
| 10 | 270 Ω, 1/8 W (R1–R8, R11, R12) | nicht kleiner, sonst wird es dem Transistor zu viel |
| 2 | 5,1 kΩ, 1/4 W (R9, R10) | ohne sie gibt ein USB-C-Netzteil keine 5 V aus |
| 1 | Trimmpoti 10 kΩ (RV1) | zum Einlöten, stellt die Helligkeit ein |
| 1 | NPN-Transistor (Q1) | BC546B |
| 1 | 47 kΩ, 1/8 W (R13) | unteres Ende des Potis |
| 1 | 100 Ω, 1/8 W (R14) | vor der Basis |
| 1 | USB-C-Platine Soldered 333011 mit Stiftleiste 8-polig | – |
| 1 | Lochbrett 7 × 9 cm, 24 × 30 Löcher (A–X, 001–030), ein Lötauge je Loch | nicht zuschneiden |
| 25 cm | blanker Draht, etwa 0,6 mm | für unten |
| 6 cm | isolierter Draht | für oben |

## Schaltplan

Das Poti (RV1) stellt die Spannung an der Basis des Transistors (Q1) ein, und der gibt den LEDs entsprechend mehr oder
weniger. Rot ist 5 V vom USB, orange das geregelte Plus für die LEDs, schwarz Minus. Wo sich Linien ohne Punkt kreuzen, sind
sie nicht verbunden.

![Schaltplan](schaltplan.svg)

## Oberseite

Das ist die Seite mit dem Aufdruck. Das Brett quer legen: **Reihe A oben, 030 rechts.**

![Oberseite](loetplan-oben.svg)

## Unterseite, durch das Brett gesehen

Das Bild ist nicht gespiegelt: 001 ist auch hier links. Drehst du das Brett um, sind links und rechts vertauscht.

![Unterseite](loetplan-unten.svg)

## Schritte

Löcher heißen wie auf dem Brett: B26 ist Reihe B, Nummer 026.

1. Die vier Ecklöcher im Brett auf 3 mm aufbohren, sie haben rund 2,6 mm.
2. Widerstände flach einlöten:
   - 10 × 270 Ω von Reihe N nach Reihe R, bei den Nummern 2, 5, 8, 11, 14, 17, 20, 23, 26 und 29
   - R9 (5,1 kΩ) von C22 nach G22
   - R10 (5,1 kΩ) von H24 nach L24
   - R13 (47 kΩ) von H15 nach L15
   - R14 (100 Ω) von E16 nach E20
3. Isolierten Draht oben vom Loch E21 zum Loch R21 legen. Er führt Plus für die LEDs über die Minusleitung.
4. Stiftleiste in B26 bis I26, USB-C-Platine darauf. Die Buchse schaut rechts über den Rand. **VUSB muss in B26 liegen,
   GND in I26:** Aufdruck ansehen, bevor du lötest.
5. Transistor einlöten, **die flache Seite zu den LEDs**: linkes Bein (Kollektor) in C19, mittleres (Basis) leicht nach vorn
   gebogen in D20, rechtes (Emitter) in C21.
6. LEDs senkrecht einlöten, bei denselben Nummern wie die 270-Ω-Widerstände: langes Bein (+) in Reihe M, kurzes in
   Reihe L. Mindestens 2 mm Bein zwischen Lötstelle und LED-Körper lassen und je Bein höchstens 3 Sekunden löten.
7. Trimmpoti einlöten: die beiden Enden in D15 und F15, den Schleifer in E15, E14 oder E13. Diese drei Löcher werden unten
   verbunden, also nimm das, in das das mittlere Bein passt. Die Enden sind die zwei Beine, zwischen denen das Messgerät
   in jeder Stellung rund 10 kΩ zeigt. In welche Richtung es heller wird, hängt vom Poti ab.
8. Unten verbinden, alle Drähte liegen gerade:
   - Plus vom USB: B26 bis B14, dazu B15 bis D15 und B19 bis C19
   - Plus für die LEDs: Reihe R von 2 bis 29, dazu C21 bis E21
   - Minus: Reihe L von 2 bis 29, dazu I26 bis L26 und G22 bis L22
   - je LED Reihe M mit Reihe N, dafür reicht das umgebogene lange Bein
   - C26 mit C22, H26 mit H24
   - D20 mit E20, E13 bis E16, F15 bis H15

## Messen, bevor Strom drankommt

| Zwischen | Soll |
|---|---|
| B26 (Plus) und I26 (Minus) | kein Piepsen |
| C26 (CC1) und I26 (Minus) | rund 5,1 kΩ |
| H26 (CC2) und I26 (Minus) | rund 5,1 kΩ |
| B26 (Plus) und C26 (CC1) | kein Piepsen |
| B26 (Plus) und Loch R2 (Plus für die LEDs) | kein Piepsen |
| F15 und I26 (Minus) | rund 47 kΩ |

Danach USB-C anstecken: Alle zehn LEDs leuchten und lassen sich von rund 10 % bis voll
verstellen. Voll aufgedreht brauchen sie zusammen rund 0,05 A. Danach geht es
in der Anleitung für den Karton unter [Bauen](../README.md#bauen) weiter, Schritt 3.

## Drehpoti außen statt Trimmpoti

Das Poti sitzt dann mit zwei gedruckten, [angeklebten Scheiben](../TEILE.md#6--scheiben-für-ein-drehpoti) in der Kartonwand und das
Trimmpoti entfällt. Drei isolierte Litzen führen aus seinen Löchern dorthin. Auf die Achse gesehen, Anschlüsse nach unten:
D15 zum rechten, E15 zum mittleren, F15 zum linken Anschluss. Dann wird es nach rechts heller.

| Aufdruck | Geht es? |
|---|---|
| B10K | ja, R13 bleibt bei 47 kΩ |
| B50K | ja, aber R13 mit 220 kΩ einlöten, sonst wird es noch schneller dunkel. Auch so wirkt vor allem die obere Hälfte der Drehung. Beim Messen zeigt F15 dann 220 kΩ |
| B1M | nein, viel zu hochohmig für den Transistor |
