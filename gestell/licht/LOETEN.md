# Leuchtleiste löten

Gebaut. Schaltung und Lötplan kommen aus [edakit](https://github.com/tgd1975/edakit) und sind dort geprüft:
Schaltplan, Simulation von 4,75 bis 5,5 V und Lochraster ohne Fehler. Die Zeichnungen macht `loetbilder.py` direkt
aus diesem Lötplan. So sieht die Leuchtleiste fertig aus, auf dem Lichthalter und mit
angestecktem Drehpoti:

![Foto: Leuchtleiste auf dem Lichthalter mit Drehpoti](../../docs/bilder/scan-karton/leuchtleiste.webp)

## Teile

| Menge | Teil | Hinweis |
|---:|---|---|
| 10 | LED weiß 3 mm, XL-304UWC | klar, 30°, LCSC C2895459 |
| 10 | 330 Ω, 1/8 W (R1–R8, R11, R12) | nicht 220 Ω, das belastet den Transistor zu stark |
| 2 | 5,1 kΩ, 1/4 W (R9, R10) | ohne sie gibt ein USB-C-Netzteil keine 5 V aus |
| 1 | 220 kΩ, 1/8 W (R13) | damit es ganz unten nicht finster wird |
| 1 | 100 Ω, 1/8 W (R14) | vor der Basis des Transistors |
| 1 | Drehpoti B50K mit angelöteten Drähten in Schwarz, Weiß und Grau, am Ende je eine Steckbuchse (RV1) | stellt die Helligkeit ein |
| 1 | Stiftleiste 3-polig, 2,54 mm | zum Anstecken des Potis |
| 1 | NPN-Transistor BC546B (Q1) | – |
| 1 | Elko 47 µF, mindestens 16 V (C1) | glättet das Licht |
| 1 | USB-C-Platine Soldered 333011 mit Stiftleiste 8-polig (J1) | – |
| 1 | Lochbrett 7 × 9 cm, 24 × 30 Löcher (A–X, 001–030), ein Lötauge je Loch | nicht zuschneiden |
| 35 cm | blanker Draht, etwa 0,6 mm | für unten |
| 5 cm | isolierter Draht | für oben |

## Schritt für Schritt

Löcher heißen wie auf dem Brett: M26 ist Reihe M, Nummer 026. Im Bild ist das neue Teil kräftig, was schon sitzt, ist blass.

### Schritt 1: Brett aufbohren und richtig hinlegen

![Beide Seiten des Bretts](schritte/1-brett.svg)

Die vier Ecklöcher auf 3 mm aufbohren, sie haben rund 2,6 mm. Die Bauteile kommen auf die Seite mit dem weißen Aufdruck. Das
Brett quer legen: **Reihe A oben, 030 rechts.** Zum Löten über die lange Kante umdrehen, dann bleibt 030 rechts.

Ab jetzt jedes Bein gleich nach dem Einsetzen unten anlöten und knapp abzwicken, nur das lange LED-Bein bleibt vorerst lang.
Abgezwickte Widerstandsbeine aufheben.

### Schritt 2: Zehn Widerstände 330 Ω

![Zehn Widerstände](schritte/2-vorwiderstaende.svg)

Von Reihe D nach Reihe H, bei den Nummern 2, 5, 8, 11, 14, 17, 20, 23, 26 und 29.

### Schritt 3: Vier einzelne Widerstände

![Vier Widerstände](schritte/3-widerstaende.svg)

Vor dem Einlöten nachmessen, die Ringe sind leicht zu verwechseln.

### Schritt 4: Isolierter Draht

![Isolierter Draht](schritte/4-draht.svg)

Er führt das Plus der LEDs über die anderen Leitungen hinweg. Im Loch O21 steckt später ein Bein des Transistors: das blanke
Ende daneben legen und das Loch frei lassen.

### Schritt 5: Zehn LEDs

![Zehn LEDs](schritte/5-leds.svg)

**Langes Bein (+) in Reihe I, kurzes in Reihe J.** Senkrecht einlöten, je Bein höchstens 3 Sekunden. Das lange Bein unten noch
nicht abzwicken, es wird in Schritt 11 gebraucht.

### Schritt 6: Transistor

![Transistor](schritte/6-transistor.svg)

**Die flache Seite schaut zu Reihe X**, also weg von den LEDs. Das mittlere Bein kommt eine Reihe weiter,
Richtung Reihe X.

### Schritt 7: USB-C-Platine

![USB-C-Platine](schritte/7-usb.svg)

Zuerst die Stiftleiste in M26 bis T26, dann die Platine darauf. **VUSB muss in M26 liegen, GND in T26.** Steht es auf deiner
Platine umgekehrt, nicht löten.

### Schritt 8: Kondensator

![Kondensator](schritte/8-elko.svg)

**Der helle Streifen mit dem Minus schaut zu Reihe X.** Verkehrt herum geht der Elko kaputt.

### Schritt 9: Stiftleiste für das Drehpoti

![Stiftleiste und Farben der Drähte](schritte/9-drehpoti.svg)

Die Stiftleiste in P15, Q15 und R15 einlöten, die langen Stifte nach oben. Die Drähte des Potis werden nur angesteckt:

| Draht | Stift |
|---|---|
| Schwarz | P15, den LEDs am nächsten |
| Weiß | Q15 |
| Grau | R15 |

**Schwarz ist hier Plus, nicht Minus.** Sind Schwarz und Grau vertauscht, geht nichts kaputt, es wird nur nach links statt nach
rechts heller.

### Schritt 10: Minus verbinden

![Minus auf der Lötseite](schritte/10-minus.svg)

Ab hier kommen die Drähte auf die Lötseite. Blanken Draht gerade über die Lötaugen legen und anlöten: **an jedem Bein, an jedem
Drahtende und überall, wo sich zwei Drähte treffen.** Das gilt auch für Schritt 11.

### Schritt 11: Plus und die kurzen Stücke

![Plus und kurze Stücke auf der Lötseite](schritte/11-plus.svg)

Der blaue Rahmen ist unten vergrößert. Für die kurzen Stücke reichen abgezwickte Beine der Widerstände,
O21–N21 ist das blanke Ende aus Schritt 4. Kein Draht kreuzt
einen anderen; berühren sich Rot und Schwarz, ist das ein Kurzschluss.

### Schritt 12: Messen, bevor Strom drankommt

![Messpunkte auf der Lötseite](schritte/12-messen.svg)

Poti angesteckt, USB nicht:

| Zwischen | Soll |
|---|---|
| M26 (Plus) und T26 (Minus) | kein Piepsen |
| N26 (CC1) und T26 | rund 5,1 kΩ |
| S26 (CC2) und T26 | rund 5,1 kΩ |
| M26 und N26 | kein Piepsen |
| M26 und D2 (Plus für die LEDs) | kein Piepsen |
| P15 und R15 (Enden des Potis) | rund 50 kΩ |
| R15 und T26 | rund 220 kΩ; fängt niedrig an und steigt rund eine halbe Minute lang |

Danach USB-C anstecken: Alle zehn LEDs leuchten. Nach rechts gedreht wird es heller, voll aufgedreht brauchen sie zusammen rund
0,04 A. Der Kondensator lädt sich erst auf, daher geht das Licht bei kleiner Helligkeit erst nach rund 5 Sekunden an. In der
Mittelstellung ist es nur mehr rund ein Viertel so hell, geregelt wird vor allem in der rechten Hälfte.

Weiter geht es in der Anleitung für den Karton unter [Bauen](../README.md#bauen), Schritt 3.

## Fertig

![Fertige Leuchtleiste von beiden Seiten](schritte/fertig.svg)

Die gebaute Leuchtleiste, beide Seiten so gedreht wie in den Zeichnungen. Die zwei Drahtbügel halten nur das Kabel des Potis
und sind nirgends angelötet:

![Foto: bestückte Seite](../../docs/bilder/scan-karton/bestueckt.webp)

![Foto: Lötseite](../../docs/bilder/scan-karton/loetseite.webp)

## Schaltplan

Das Poti (RV1) stellt die Spannung an der Basis des Transistors (Q1) ein, und der gibt den LEDs entsprechend mehr oder weniger.
Der Kondensator (C1) hält diese Spannung ruhig: Störungen vom Netzteil kommen dadurch kaum mehr bei den LEDs an. Rot ist 5 V vom
USB, orange das geregelte Plus für die LEDs, schwarz Minus. Wo sich Linien ohne Punkt kreuzen, sind sie nicht verbunden.

![Schaltplan](schaltplan.svg)
