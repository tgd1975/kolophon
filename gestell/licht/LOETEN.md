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
| 1 | Europlatine, auf 160 × 46 mm = 63 × 18 Löcher geschnitten, ein Lötauge je Loch | – |
| 35 cm | blanker Draht, etwa 0,6 mm | – |

## Oberseite

![Oberseite](loetplan-oben.svg)

## Unterseite, durch die Platine gesehen

Das Bild ist nicht gespiegelt: A1 liegt auch hier links oben. Drehst du die Platine um, ist links und rechts vertauscht.

![Unterseite](loetplan-unten.svg)

## Schritte

1. Europlatine auf 18 Lochreihen schneiden. Bohren musst du nichts, der Halter klemmt sie am Rand.
2. Widerstände flach einlöten:
   - 10 × 220 Ω von Reihe 3 nach Reihe 7, in den Spalten K, N, Q, W, AC, AI, AO, AU, AX, BA
   - R9 (5,1 kΩ) von BB4 nach BB8
   - R10 (5,1 kΩ) von BC9 nach BC16
3. Stiftleiste in BD3 bis BD10, USB-C-Platine darauf. Die Buchse schaut rechts über den Rand. **VUSB muss in BD3
   liegen, GND in BD10:** Aufdruck ansehen, bevor du lötest.
4. LEDs senkrecht einlöten, in denselben Spalten wie die 220-Ω-Widerstände: langes Bein (+) in Reihe 9, kurzes in
   Reihe 10. Mindestens 2 mm Bein zwischen Lötstelle und LED-Körper lassen und je Bein höchstens 3 Sekunden löten.
5. Unten verbinden, alle Drähte liegen gerade:
   - Plus: Draht von K3 bis BD3
   - Minus: Draht von K10 bis BD10, dazu BB8 bis BB10 und BC16 bis BC10
   - je LED Reihe 7 mit Reihe 9
   - BD4 mit BB4, BD9 mit BC9

## Messen, bevor Strom drankommt

| Zwischen | Soll |
|---|---|
| K3 (Plus) und BD10 (Minus) | kein Piepsen |
| BD4 (CC1) und BD10 (Minus) | rund 5,1 kΩ |
| BD9 (CC2) und BD10 (Minus) | rund 5,1 kΩ |
| BD3 (Plus) und BD4 (CC1) | kein Piepsen |

Danach USB-C anstecken: Alle zehn LEDs leuchten, zusammen brauchen sie rund 0,1 A.

Ist es zu dunkel, passen in die Spalten T, Z, AF, AL und AR noch fünf weitere LEDs, jede mit 220 Ω und derselben Brücke.

## Einbauen

Weiter geht es in der Anleitung für den Karton unter [Bauen](../README.md#bauen), Schritt 3.
