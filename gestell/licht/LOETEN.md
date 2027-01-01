# Leuchtleiste löten

Noch nicht gebaut. Schaltung und Lötplan kommen aus [edakit](https://github.com/tgd1975/edakit) und sind dort geprüft:
Schaltplan, Simulation von 4,75 bis 5,5 V und Lochraster ohne Fehler. `edakit perfboard` schreibt dazu eine Liste aller
Drähte mit Längen nach `build/`.

## Teile

| Menge | Teil | Hinweis |
|---:|---|---|
| 10 | LED weiß 3 mm, XL-304UWC | klar, 30°, LCSC C2895459 |
| 10 | 220 Ω, 1/8 W (R1–R8, R11, R12) | notfalls 330 Ω, dann rund ein Drittel dunkler |
| 2 | 5,1 kΩ, 1/4 W (R9, R10) | ohne sie gibt ein USB-C-Netzteil keine 5 V aus |
| 1 | USB-C-Platine Soldered 333011 mit Stiftleiste 8-polig | – |
| 1 | Lochbrett 7 × 9 cm, 24 × 30 Löcher (A–X, 001–030), ein Lötauge je Loch | nicht zuschneiden |
| 20 cm | blanker Draht, etwa 0,6 mm | für unten |
| 7 cm | isolierter Draht | für oben |

## Oberseite

Das ist die Seite mit dem Aufdruck. Das Brett quer legen: **Reihe A oben, 030 rechts.**

![Oberseite](loetplan-oben.svg)

## Unterseite, durch das Brett gesehen

Das Bild ist nicht gespiegelt: 001 ist auch hier links. Drehst du das Brett um, sind links und rechts vertauscht.

![Unterseite](loetplan-unten.svg)

## Schritte

Löcher heißen wie auf dem Brett: B26 ist Reihe B, Nummer 026.

1. Widerstände flach einlöten:
   - 10 × 220 Ω von Reihe N nach Reihe R, bei den Nummern 2, 5, 8, 11, 14, 17, 20, 23, 26 und 29
   - R9 (5,1 kΩ) von C22 nach G22
   - R10 (5,1 kΩ) von H24 nach L24
2. Isolierten Draht oben vom Loch B21 zum Loch R21 legen. Er führt Plus über die Minusleitung.
3. Stiftleiste in B26 bis I26, USB-C-Platine darauf. Die Buchse schaut rechts über den Rand. **VUSB muss in B26 liegen,
   GND in I26:** Aufdruck ansehen, bevor du lötest.
4. LEDs senkrecht einlöten, bei denselben Nummern wie die 220-Ω-Widerstände: langes Bein (+) in Reihe M, kurzes in
   Reihe L. Mindestens 2 mm Bein zwischen Lötstelle und LED-Körper lassen und je Bein höchstens 3 Sekunden löten.
5. Unten verbinden, alle Drähte liegen gerade:
   - Plus: Reihe R von 2 bis 29, dazu B26 bis B21
   - Minus: Reihe L von 2 bis 29, dazu I26 bis L26 und G22 bis L22
   - je LED Reihe M mit Reihe N, dafür reicht das umgebogene lange Bein
   - C26 mit C22, H26 mit H24

## Messen, bevor Strom drankommt

| Zwischen | Soll |
|---|---|
| B26 (Plus) und I26 (Minus) | kein Piepsen |
| C26 (CC1) und I26 (Minus) | rund 5,1 kΩ |
| H26 (CC2) und I26 (Minus) | rund 5,1 kΩ |
| B26 (Plus) und C26 (CC1) | kein Piepsen |

Danach USB-C anstecken: Alle zehn LEDs leuchten, zusammen brauchen sie rund 0,1 A.

## Einbauen

Weiter geht es in der Anleitung für den Karton unter [Bauen](../README.md#bauen), Schritt 3.
