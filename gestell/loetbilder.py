# /// script
# requires-python = ">=3.11"
# ///
"""Ein Bild je Lötschritt für licht/LOETEN.md, gezeichnet aus dem Lötplan licht/hardware/boards/main.toml. Maße in mm.

Die Oberseite liegt quer: Reihe A oben, 030 rechts. Die Lötseite sieht man nach dem Umdrehen über die lange Kante: 030 bleibt
rechts, Reihe A liegt unten. So stehen auch die Nummern auf dem echten Brett.
"""

import re, tomllib
from pathlib import Path

LICHT = Path(__file__).resolve().parent / "licht"
PLAN = tomllib.loads((LICHT / "hardware/boards/main.toml").read_text())
T = 2.54
# Brett gemessen ab Loch A1: Rand und Ecklöcher
LINKS, RECHTS, OBEN, UNTEN = -8.2, 81.6, -7.2, 62.6
ECKEN = [(x, y) for x in (-4.2, 77.9) for y in (-2.3, 23 * T)]
TIEF = UNTEN - OBEN
BLAU, GRAU, ROT, ORANGE, SCHWARZ, GRUEN = "#1457b8", "#8a8a8a", "#d42020", "#e07b00", "#1b1b1b", "#1f8a3b"
NETZ = {"VBUS": ROT, "VLED": ORANGE, "GND": SCHWARZ}
RING = dict(og="#ee7f1b", br="#7a4320", sw="#151515", rt="#cf2222", ge="#f2cf1d", gn="#2e9440", go="#c9a13b")
RINGE = {"330": "og og br go", "5.1k": "gn br sw br br", "220k": "rt rt ge go", "100": "br sw br go"}


def loch(s):  # edakit nennt erst die Nummer als Buchstaben, dann die Reihe als Zahl: M13 ist Nummer 13, Reihe M
    b, z = re.fullmatch(r"([A-Z]+)(\d+)", s).groups()
    n = 0
    for c in b:
        n = 26 * n + ord(c) - 64
    return n, int(z)


name = lambda p: f"{chr(64 + p[1])}{p[0]}"
LED = {k: (loch(v["anode"]), loch(v["cathode"])) for k, v in PLAN["place"].items() if k[0] == "D"}
R = {}
for k, v in PLAN["place"].items():
    if re.fullmatch(r"R\d+", k):
        (n, r), s = loch(v["at"]), v["span"]
        R[k] = ((n, r), {0: (n + s, r), 90: (n, r - s), 270: (n, r + s)}[v["rot"]])
WERT = {k: "330" for k in R} | {"R9": "5.1k", "R10": "5.1k", "R13": "220k", "R14": "100"}
VOR = [k for k in R if WERT[k] == "330"]
DRAHT = [(w["net"], *map(loch, w["path"]), w["side"]) for w in PLAN["wire"]]
n0, r0 = loch(PLAN["place"]["J1"]["at"])
USB = {s: (n0, r0 - i) for i, s in enumerate(("GND", "CC2", "SBU2", "D−", "D+", "SBU1", "CC1", "VUSB"))}
n0, r0 = loch(PLAN["place"]["Q1"]["at"])
Q = dict(C=(n0, r0), B=(n0 + 1, r0 + 1), E=(n0 + 2, r0))
n0, r0 = loch(PLAN["place"]["C1"]["at"])
ELKO = {"+": (n0, r0), "−": (n0, r0 + 1)}
n0, r0 = loch(PLAN["place"]["RV1"]["at"])
# Drähte am Poti; auf die Achse gesehen, Anschlüsse nach unten, von rechts nach links
POTI = [((n0, r0), "schwarz", "#1b1b1b", "#fff"), ((n0, r0 + 1), "weiß", "#fff", "#1b1b1b"), ((n0, r0 + 2), "grau", "#8c8c8c", "#fff")]

# --- Zeichnen


def text(x, y, s, g=3, farbe="#222", anker="start", fett=False, dreh=None, hof=False):
    t = f' transform="rotate({dreh} {x:.2f} {y:.2f})"' if dreh else ""
    h = ' stroke="#fff" stroke-width=".9" paint-order="stroke" stroke-linejoin="round"' if hof else ""
    return f'<text x="{x:.2f}" y="{y:.2f}" font-size="{g}" fill="{farbe}" text-anchor="{anker}"{" font-weight=\"bold\"" if fett else ""}{h}{t}>{s}</text>'


def zeilen(x, y, s, g=3, **k):
    return "".join(text(x, y + i * g * 1.4, z, g, **k) for i, z in enumerate(s.split("\n")))


def linie(x0, y0, x1, y1, f="#222", b=0.4, extra=""):
    return f'<line x1="{x0:.2f}" y1="{y0:.2f}" x2="{x1:.2f}" y2="{y1:.2f}" stroke="{f}" stroke-width="{b}" {extra}/>'


def zug(p, f="#222", b=0.4, fuell="none", extra=""):
    return f'<polyline points="{" ".join(f"{x:.2f},{y:.2f}" for x, y in p)}" fill="{fuell}" stroke="{f}" stroke-width="{b}" {extra}/>'


def kasten(x, y, w, h, fuell="none", f="#222", b=0.3, r=0.0, extra=""):
    return f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" rx="{r}" fill="{fuell}" stroke="{f}" stroke-width="{b}" {extra}/>'


def kreis(x, y, r, fuell="none", f="#222", b=0.3, extra=""):
    return f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{fuell}" stroke="{f}" stroke-width="{b}" {extra}/>'


def pfeil(x0, y0, x1, y1, f=BLAU, b=0.5):
    return linie(x0, y0, x1, y1, f, b, f'marker-end="url(#p{f[1:]})"')


def gruppe(x, y, *z, s=1.0, deck=1.0):
    return f'<g transform="translate({x:.2f} {y:.2f}) scale({s})" opacity="{deck}">{"".join(map(str, z))}</g>'


def bild(datei, b, h, *z):
    spitzen = "".join(
        f'<marker id="p{f[1:]}" viewBox="0 0 6 6" refX="5" refY="3" markerWidth="5" markerHeight="5" orient="auto"><path d="M0,0 L6,3 L0,6 z" fill="{f}"/></marker>'
        for f in (BLAU, ROT, SCHWARZ)
    )
    (LICHT / "schritte").mkdir(exist_ok=True)
    (LICHT / f"schritte/{datei}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {b} {h}" width="{b * 6}" height="{h * 6}" font-family="DejaVu Sans, Arial, sans-serif" stroke-linecap="round">'
        f'<defs>{spitzen}</defs><rect width="{b}" height="{h}" rx="2" fill="#fff"/>{"".join(z)}</svg>\n'
    )


class Seite:
    """Eine Seite des Bretts. Ursprung des Bilds ist ihre linke obere Ecke."""

    def __init__(s, unten=False, aktiv=()):
        s.unten, s.z = unten, []
        nr, rh = {p[0] for p in aktiv}, {p[1] for p in aktiv}
        brett, auge = ("#c98a58", "#f0c08e") if unten else ("#f3d3a8", "#a06a3a")
        s.z.append(kasten(0, 0, RECHTS - LINKS, TIEF, brett, "#7d4a22", 0.4, 0.6))
        for x, y in ECKEN:
            s.z.append(kreis(x - LINKS, s.hoehe(y), 1.3, "#fff", "#7d4a22"))
        punkte = "".join(f"M{x:.2f} {y:.2f}h.01" for n in range(1, 31) for r in range(1, 25) for x, y in [s((n, r))])
        for f, dick in ((auge, 1.7), ("#4a2c14", 0.84)) if unten else ((auge, 0.84),):  # Punkte statt Kreise: kleine Dateien
            s.z.append(f'<path d="{punkte}" stroke="{f}" stroke-width="{dick}"/>')
        for n in range(1, 31):
            x, y = s((n, 1))
            an = n in nr
            y += 2.0 if unten else -5.6
            s.z.append(text(x - 0.7, y, f"{n:03}", 1.9, BLAU if an else "#5b3415", fett=an, dreh=90))
        for r in range(1, 25):
            x, y = s((30, r))
            an = r in rh
            s.z.append(text(x + (10.2 if unten else 1.7), y + 0.75, chr(64 + r), 2.1, BLAU if an else ("#999" if unten else "#5b3415"), "middle", an))

    def hoehe(s, y):
        return UNTEN - y if s.unten else y - OBEN

    def __call__(s, p):
        return (p[0] - 1) * T - LINKS, s.hoehe((p[1] - 1) * T)

    def marke(s, p, dx=0.0, dy=0.0, f=BLAU, anker="middle", g=2.6):
        x, y = s(p)
        s.z.append(kreis(x, y, 0.75, "none", f, 0.4) + text(x + dx, y + dy + 0.9, name(p), g, f, anker, True, hof=True))

    def draht(s, a, b, f, dick=1.0):
        s.z.append(linie(*s(a), *s(b), f, dick))

    # Bauteile von oben
    def widerstand(s, k, an):
        (x0, y0), (x1, y1) = s(R[k][0]), s(R[k][1])
        quer, breit = y0 == y1, 2.4 if WERT[k] == "5.1k" else 1.8
        lang, mx, my = 6.3 if WERT[k] == "5.1k" else 4.2, (x0 + x1) / 2, (y0 + y1) / 2
        g = [linie(-abs(x1 - x0 + y1 - y0) / 2, 0, abs(x1 - x0 + y1 - y0) / 2, 0, "#777", 0.5), kasten(-lang / 2, -breit / 2, lang, breit, "#a9cfe6" if breit > 2 else "#e8d2a0", "#555", 0.25, 0.7)]
        teile = RINGE[WERT[k]].split()
        g += [kasten(-lang / 2 + lang * (i + 1) / (len(teile) + 1) - 0.25, -breit / 2, 0.5, breit, RING[c], "none", 0) for i, c in enumerate(teile)]
        s.z.append(f'<g transform="translate({mx:.2f} {my:.2f}) rotate({0 if quer else 90})" opacity="{1 if an else 0.35}">{"".join(g)}</g>')

    def led(s, k, an):
        (x, a), (_, c) = s(LED[k][0]), s(LED[k][1])
        y, w = (a + c) / 2, 1 if c > a else -1
        f = 1.35 * w  # abgeflachte Seite bei Minus
        d = (1.9**2 - 1.35**2) ** 0.5
        weg = f'<path d="M{x - d:.2f},{y + f:.2f} A1.9,1.9 0 1 {1 if w > 0 else 0} {x + d:.2f},{y + f:.2f} Z" fill="#fff7c9" stroke="#8a7a20" stroke-width=".35"/>'
        s.z.append(f'<g opacity="{1 if an else 0.45}">{weg}{linie(x - d, y + f, x + d, y + f, "#333", 0.7)}{text(x, a + 0.9, "+", 2.6, ROT, "middle", True)}</g>')

    def transistor(s, an):
        (x, y) = s((Q["B"][0], Q["C"][1]))
        h = 1.3
        d = (2.4**2 - h**2) ** 0.5
        s.z.append(
            f'<g opacity="{1 if an else 0.4}"><path d="M{x - d:.2f},{y + h:.2f} A2.4,2.4 0 1 1 {x + d:.2f},{y + h:.2f} Z" fill="#3a3a3a" stroke="#111" stroke-width=".3"/>'
            + "".join(linie(x + (i - 1) * 1.27, y, *s(p), "#999", 0.45) for i, p in enumerate(Q.values()))
            + linie(x - d, y + h, x + d, y + h, "#ffb000" if an else "#111", 0.6)
            + "</g>"
        )

    def usb(s, an):
        x, y = s(USB["VUSB"])
        _, y1 = s(USB["GND"])
        m = (y + y1) / 2
        g = [kasten(x - 1.5, m - 11, 22, 22, "#6a3fa0" if an else "#8d7aa8", "#333", 0.3, 0.6), kasten(x + 20.5 - 7.3, m - 4.5, 8.3, 9, "#cfcfcf", "#444", 0.3, 0.8)]
        for k, p in USB.items():
            px, py = s(p)
            g.append(kasten(px - 0.5, py - 0.5, 1, 1, "#e7c04a", "#333", 0.15) + text(px + 1.4, py + 0.7, k, 1.9, "#fff", fett=k in ("VUSB", "GND")))
        s.z.append(f'<g opacity="{1 if an else 0.4}">{"".join(g)}</g>')

    def elko(s, an):
        (x, a), (_, c) = s(ELKO["+"]), s(ELKO["−"])
        y = (a + c) / 2
        s.z.append(
            f'<g opacity="{1 if an else 0.4}">{kreis(x, y, 2.5, "#26477f", "#111")}<path d="M{x - 1.9:.2f},{y + 1.62:.2f} A2.5,2.5 0 0 0 {x + 1.9:.2f},{y + 1.62:.2f} Z" fill="#d9e2f2"/>'
            f'{text(x, a + 0.9, "+", 2.6, "#fff", "middle", True)}{text(x, c + 1.2, "−", 2.4, "#111", "middle", True)}</g>'
        )

    def isoliert(s, an):
        for netz, a, b, seite in DRAHT:
            if seite == "top":
                s.z.append(f'<g opacity="{1 if an else 0.4}">{linie(*s(a), *s(b), "#b35c00", 1.5)}{linie(*s(a), *s(b), "#ffa640", 1.0)}</g>')

    def stifte(s, an):
        (x, y0), (_, y1) = s(POTI[0][0]), s(POTI[-1][0])
        k = kasten(x - 1.25, y0 - 1.25, 2.5, y1 - y0 + 2.5, "#222", "#000", 0.2, 0.2)
        s.z.append(f'<g opacity="{1 if an else 0.4}">{k}{"".join(kasten(x - 0.45, s(p[0])[1] - 0.45, 0.9, 0.9, "#e7c04a", "#555", 0.1) for p in POTI)}</g>')

    def fertig(s, *was, neu=()):  # was schon drin ist blass, was neu ist kräftig
        for w in (*was, *neu):
            an = w in neu
            if w == "vor":
                [s.widerstand(k, an) for k in VOR]
            elif w == "rest":
                [s.widerstand(k, an) for k in R if k not in VOR]
            elif w == "led":
                [s.led(k, an) for k in LED]
            else:
                getattr(s, w)(an)

    def __str__(s):
        return "".join(s.z)


B = RECHTS - LINKS  # Breite des Bretts
KOPF = 9.0  # Platz für die Zeile über dem Bild
unter_brett = lambda y=KOPF + TIEF + 4.5: text(3, y, "Oberseite: Reihe A oben, 030 rechts", 3, GRAU)


def schnitt(x, y, breite):  # Brett von der Seite, Oberkante bei y
    return kasten(x, y, breite, 1.6, "#f3d3a8", "#7d4a22", 0.3)


def ringbild(x, y, wert, s=1.0):  # Widerstand groß, liegend
    teile = RINGE[wert].split()
    g = [linie(-16, 0, 16, 0, "#888", 0.9), kasten(-9, -3, 18, 6, "#e8d2a0" if len(teile) == 4 else "#a9cfe6", "#555", 0.4, 2.2)]
    g += [kasten(-7 + i * (14 / len(teile)) + 0.6, -3, 1.7, 6, RING[c], "none", 0) for i, c in enumerate(teile)]
    return gruppe(x, y, *g, s=s)


def lupe(s, von, bis, x, y, f):  # Ausschnitt des Bretts von Loch zu Loch, f-fach vergrößert, mit Rahmen im kleinen Bild
    (x0, y0), (x1, y1) = s(von), s(bis)
    x0, x1, y0, y1 = min(x0, x1) - 1.6, max(x0, x1) + 1.6, min(y0, y1) - 1.6, max(y0, y1) + 1.6
    w, h = x1 - x0, y1 - y0
    gross = f'<svg x="{x}" y="{y}" width="{w * f:.2f}" height="{h * f:.2f}" viewBox="{x0:.2f} {y0:.2f} {w:.2f} {h:.2f}">{s}</svg>' + kasten(x, y, w * f, h * f, "none", BLAU, 0.6)
    return gross, kasten(x0, y0, w, h, "none", BLAU, 0.5)


# 1 Brett: beide Seiten und wie man umdreht
o, u = Seite(aktiv=[(30, 1)]), Seite(True, aktiv=[(30, 1)])
for x, y in ECKEN:
    o.z.append(kreis(x - LINKS, o.hoehe(y), 2.5, "none", ROT, 0.7))
bild(
    "1-brett", 203, 92,
    text(4, 6, "Oberseite: hier sitzen die Bauteile", 3.8, fett=True), text(108, 6, "Lötseite: nach dem Umdrehen", 3.8, fett=True),
    gruppe(4, KOPF, o), gruppe(108, KOPF, u),
    '<path d="M95.500,70 C100,76 102,40 105.500,36" fill="none" stroke="#1457b8" stroke-width=".9" marker-end="url(#p1457b8)"/>',
    text(4, 84, "Rot: auf 3 mm aufbohren. Reihe A oben, 030 rechts.", 3.1, ROT),
    zeilen(108, 84, "Über die lange Kante umdrehen: 030 bleibt rechts, Reihe A liegt jetzt\nunten. Die Buchstaben stehen auf dieser Seite nicht auf dem Brett.", 2.65, farbe=BLAU),
)

# 2 Vorwiderstände
s = Seite(aktiv=[p for k in VOR for p in R[k]])
s.fertig(neu=["vor"])
x, y = 108, 20
bild(
    "2-vorwiderstaende", 175, 84,
    text(4, 6, "10 × 330 Ω, Reihe D bis H", 3.8, fett=True), gruppe(4, KOPF, s), unter_brett(),
    ringbild(140, 22, "330"), text(140, 31, "orange – orange – braun – gold", 3, anker="middle"), text(140, 36, "Richtung egal", 3.4, GRUEN, "middle", True),
    schnitt(118, 62, 44), zug([(130, 69), (130, 58.5), (150, 58.5), (150, 69)], "#888", 0.8), kasten(135, 56.4, 10, 4.2, "#e8d2a0", "#555", 0.3, 1.4),
    text(130, 73, "D", 3.2, BLAU, "middle", True), text(150, 73, "H", 3.2, BLAU, "middle", True), text(140, 51, "flach aufs Brett", 3, anker="middle"),
)

# 3 die vier übrigen Widerstände
rest = [k for k in ("R9", "R10", "R14", "R13")]
s = Seite(aktiv=[p for k in rest for p in R[k]])
s.fertig("vor", neu=["rest"])
for k in rest:
    a, b = R[k]
    if a[1] == b[1]:
        s.marke(a, -0.6, -2.4), s.marke(b, 0.6, -2.4)
    else:
        oben, unten = sorted((a, b), key=lambda p: p[1])
        s.marke(oben, -3.2, 0), s.marke(unten, -3.2, 0)
d = []
FARBEN = {"5.1k": "grün – braun – schwarz – braun – braun", "220k": "rot – rot – gelb – gold", "100": "braun – schwarz – braun – gold"}
for i, k in enumerate(rest):
    yy, (a, b) = 15 + i * 17, R[k]
    wert = {"5.1k": "5,1 kΩ", "220k": "220 kΩ", "100": "100 Ω"}[WERT[k]]
    d += [ringbild(117, yy, WERT[k], 0.62), text(130, yy - 1.2, f"{k}: {wert}, {name(a)} nach {name(b)}", 2.9, fett=True), text(130, yy + 3.2, FARBEN[WERT[k]], 2.2, "#444")]
bild("3-widerstaende", 180, 84, text(4, 6, "Vier einzelne Widerstände", 3.8, fett=True), gruppe(4, KOPF, s), unter_brett(), *d, text(130, 80, "Richtung egal", 3.2, GRUEN, "middle", True))

# 4 isolierter Draht
netz, a, b, _ = next(w for w in DRAHT if w[3] == "top")
a, b = sorted((a, b), key=lambda p: p[1])
s = Seite(aktiv=[a, b])
s.fertig("vor", "rest", neu=["isoliert"])
s.marke(a, 0, -3), s.marke(b, -4.2, 0)
bild(
    "4-draht", 175, 84,
    text(4, 6, f"Isolierter Draht von {name(a)} nach {name(b)}, auf der Oberseite", 3.8, fett=True), gruppe(4, KOPF, s), unter_brett(),
    schnitt(112, 40, 54),
    zug([(121, 46), (121, 37.5), (157, 37.5), (157, 44), (163, 44)], "#9a9a9a", 0.9), linie(122.5, 37.5, 155.5, 37.5, "#b35c00", 2.2), linie(122.5, 37.5, 155.5, 37.5, "#ffa640", 1.6),
    text(121, 51, name(a), 3.2, BLAU, "middle", True), text(157, 51, name(b), 3.2, BLAU, "middle", True), text(165, 51, name(Q["E"]), 3.2, GRAU, "middle", True),
    zeilen(139, 22, "Isolierung bleibt dran,\nan jedem Ende 5 mm abisolieren", 2.9, anker="middle"),
    zeilen(139, 60, f"Unten bei {name(b)} das blanke Ende\nzu {name(Q['E'])} biegen und liegen lassen", 2.9, anker="middle"),
)

# 5 LEDs
s = Seite(aktiv=[p for v in LED.values() for p in v])
s.fertig("vor", "rest", "isoliert", neu=["led"])


def led_seite(x, y):  # Brettoberkante bei y, Blick von 001 her: Reihe I links, J rechts; 4-fach
    f = 4
    return [
        linie(x - 1.27 * f, y - 2 * f, x - 1.27 * f, y + 15, "#888", 1.5), linie(x + 1.27 * f, y - 2 * f, x + 1.27 * f, y + 10, "#888", 1.5),
        kasten(x - 1.9 * f, y - 3 * f, 3.5 * f, f, "#fff7c9", "#8a7a20", 0.5),
        f'<path d="M{x - 1.5 * f},{y - 3 * f} V{y - 5.6 * f} A{1.5 * f},{1.5 * f} 0 0 1 {x + 1.5 * f},{y - 5.6 * f} V{y - 3 * f} Z" fill="#fff7c9" stroke="#8a7a20" stroke-width=".5"/>',
        linie(x + 1.6 * f, y - 3 * f, x + 1.6 * f, y - 2 * f, "#333", 1.3),
        kasten(x - 20, y, 40, 5, "#f3d3a8", "#7d4a22", 0.3),
    ]


n = LED["D1"]
bild(
    "5-leds", 175, 84,
    text(4, 6, "10 LEDs, Reihe I und J", 3.8, fett=True), gruppe(4, KOPF, s), unter_brett(),
    *led_seite(136, 46),
    text(118, 60.5, f"{chr(64 + n[0][1])}  +", 4.2, ROT, "middle", True), text(152, 60.5, f"−  {chr(64 + n[1][1])}", 4.2, SCHWARZ, "middle", True),
    text(117, 65.5, "langes Bein", 3, ROT, "middle"), text(153, 65.5, "kurzes Bein", 3, anker="middle"),
    zeilen(159, 24, "flache Seite\nzu Reihe J", 2.9, anker="middle"), pfeil(154, 30, 143.5, 35.5, SCHWARZ),
    linie(110, 38, 110, 46, BLAU, 0.5), linie(108.5, 38, 127.5, 38, BLAU, 0.3), linie(108.5, 46, 116, 46, BLAU, 0.3), zeilen(108, 41.5, "2 mm\nLuft", 2.8, farbe=BLAU, anker="end"),
    text(136, 74, "von der Seite 001 gesehen", 2.8, GRAU, "middle"),
)

# 6 Transistor
s = Seite(aktiv=Q.values())
s.fertig("vor", "rest", "isoliert", "led", neu=["transistor"])
s.marke(Q["C"], -2.9, 0, g=1.7), s.marke(Q["B"], 2.6, 0, g=1.7), s.marke(Q["E"], 2.9, 0, g=1.7)
gross, rahmen = lupe(s, (17, 12), (23, 19), 101, 12, 2.9)


def transistor_vorn(x, y):  # Blick auf die flache Seite, Brettoberkante bei y
    d = []
    for i, (k, p) in enumerate(Q.items()):
        px = x + (i - 1) * 11
        d += [zug([(x + (i - 1) * 4.5, y - 15), (x + (i - 1) * 4.5, y - 12), (px, y - 6), (px, y + 9)], "#888", 1.3)]
    d += [kasten(x - 9, y - 32, 18, 17, "#3a3a3a", "#111", 0.4, 0.8), zeilen(x, y - 25.5, "BC546B\nflache Seite", 2.5, farbe="#fff", anker="middle"), kasten(x - 20, y, 40, 4, "#f3d3a8", "#7d4a22", 0.3)]
    for i, (k, p) in enumerate(Q.items()):
        d += [text(x + (i - 1) * 11, y + 13, name(p), 3.4, BLAU, "middle", True), text(x + (i - 1) * 11, y + 17.5, ("Kollektor", "Basis", "Emitter")[i], 2.3, "#444", "middle")]
    return d


bild(
    "6-transistor", 214, 84,
    text(4, 6, "Transistor: flache Seite zu Reihe X, weg von den LEDs", 3.8, fett=True), gruppe(4, KOPF, s, rahmen), unter_brett(), gross,
    *transistor_vorn(184, 48), zeilen(184, 72, "Blick von Reihe X auf die flache\nSeite. Mittleres Bein zu dir biegen.", 2.8, farbe=GRAU, anker="middle"),
)

# 7 USB-C-Platine
s = Seite(aktiv=USB.values())
s.fertig("vor", "rest", "isoliert", "led", "transistor", neu=["usb"])
s.marke(USB["VUSB"], -4, 0, ROT), s.marke(USB["GND"], -4, 0, SCHWARZ)
bild(
    "7-usb", 185, 84,
    text(4, 6, "USB-C-Platine: Buchse nach rechts über den Rand", 3.8, fett=True), gruppe(4, KOPF, s), unter_brett(),
    schnitt(112, 52, 58), kasten(118, 46.6, 5, 5.4, "#222", "#000"), linie(120.5, 40, 120.5, 60, "#c9a13b", 1.3), kasten(116, 43, 57, 3.4, "#6a3fa0", "#333"),
    kasten(153, 35, 22, 8, "#cfcfcf", "#444", 0.4, 1), text(164, 40.2, "Buchse", 2.9, anker="middle"),
    text(145, 29, "Buchse oben auf der Platine", 2.9, anker="middle"),
    text(127, 50.3, "Stiftleiste", 2.7, "#444"), linie(170, 48, 170, 62, BLAU, 0.35, 'stroke-dasharray="1 1"'), text(170, 66, "Rand des Bretts", 2.7, BLAU, "middle"),
    text(120.5, 65, f"Nummer {USB['GND'][0]:03}", 2.7, BLAU, "middle"),
    text(112, 74, f"{name(USB['VUSB'])} = VUSB", 3.6, ROT, fett=True), text(148, 74, f"{name(USB['GND'])} = GND", 3.6, fett=True),
    text(112, 79.5, "Aufdruck ansehen, bevor du lötest!", 2.9, ROT),
)

# 8 Elko
s = Seite(aktiv=ELKO.values())
s.fertig("vor", "rest", "isoliert", "led", "transistor", "usb", neu=["elko"])
s.marke(ELKO["+"], -4.4, -0.4, ROT, g=1.8), s.marke(ELKO["−"], 4.4, 0.4, SCHWARZ, g=1.8)
gross, rahmen = lupe(s, (17, 16), (23, 23), 101, 12, 2.9)
x, y = 184, 50
bild(
    "8-elko", 214, 84,
    text(4, 6, "Kondensator: heller Streifen zu Reihe X", 3.8, fett=True), gruppe(4, KOPF, s, rahmen), unter_brett(), gross,
    linie(x - 5, y - 2, x - 5, y + 15, "#888", 1.3), linie(x + 5, y - 2, x + 5, y + 10, "#888", 1.3),
    kasten(x - 10, y - 37, 20, 36, "#26477f", "#111", 0.4, 1.2), kasten(x + 4, y - 36.8, 5.8, 35.6, "#d9e2f2", "none", 0, 1),
    *[text(x + 6.9, y - 29 + i * 11, "−", 6, SCHWARZ, "middle", True) for i in range(3)],
    zeilen(x - 3, y - 20, "47 µF\n25 V", 3, farbe="#fff", anker="middle"), kasten(x - 20, y, 40, 4, "#f3d3a8", "#7d4a22", 0.3),
    text(x - 11, y + 13, f"{name(ELKO['+'])}  +", 3.6, ROT, "end", True), text(x + 11, y + 13, f"−  {name(ELKO['−'])}", 3.6, SCHWARZ, "start", True),
    text(x - 11, y + 18, "langes Bein", 2.9, ROT, "end"), text(x + 11, y + 18, "Streifen", 2.9),
    text(x, 78, "von der Seite 001 gesehen", 2.8, GRAU, "middle"),
)

# 9 Stiftleiste fürs Drehpoti
def schild(x, y, s, f, schrift, g, anker="middle"):  # Text auf der Farbe des Drahts
    b = len(s) * g * 0.68 + g * 0.8
    x0 = x - b / 2 if anker == "middle" else x - b
    return kasten(x0, y - g * 0.75, b, g * 1.5, f, "#1b1b1b", g * 0.07, g * 0.3) + text(x0 + b / 2, y + g * 0.36, s, g, schrift, "middle", True)


s = Seite(aktiv=[p[0] for p in POTI])
s.fertig("vor", "rest", "isoliert", "led", "transistor", "usb", "elko", neu=["stifte"])
for p, n, f, schrift in POTI:
    x, y = s(p)
    s.z.append(schild(x - 2, y, f"{name(p)} {n}", f, schrift, 1.5, "end"))
gross, rahmen = lupe(s, (9, 14), (17, 20), 101, 14, 2.5)
x, y = 190, 32
vorn = [kasten(x - 8.4, y - 1, 16.8, 15, "#96502d", "#444", 0.4, 0.6), kreis(x, y, 8.4, "#c9ced6", "#444", 0.5)]
vorn += [kreis(x, y, 3.5, "#e5e5e5", "#444", 0.4) + kreis(x, y, 3.0, "#bdbdbd", "#444", 0.3), kasten(x - 9, y - 1.45, 1.5, 2.9, "#555", "#111", 0.3)]
for i, (p, n, f, schrift) in enumerate(reversed(POTI)):
    px, weit = x + (i - 1) * 5, x + (i - 1) * 15
    vorn += [kreis(px, y + 11.5, 1, "#ddd", "#444", 0.3)]
    vorn += [zug([(px, y + 12), (px, y + 18), (weit, y + 23), (weit, y + 27)], g, b) for g, b in (("#1b1b1b", 1.9), (f, 1.3))]
    vorn += [schild(weit, y + 30, n, f, schrift, 2.5), text(weit, y + 36.5, name(p), 3.2, BLAU, "middle", True)]
bild(
    "9-drehpoti", 216, 84,
    text(4, 6, "Stiftleiste in P15, Q15 und R15", 3.8, fett=True), gruppe(4, KOPF, s, rahmen), unter_brett(), gross,
    zeilen(x, 9, "Poti von vorn, auf die Achse\ngesehen, Anschlüsse unten", 2.8, anker="middle", fett=True), *vorn,
    text(x - 12, y + 5, "Nippel", 2.4, "#444", "end"), linie(x - 14, y + 2.5, x - 9.4, y + 0.5, "#444", 0.3),
    '<path d="M180,24 A12.500,12.500 0 0 1 200,24" fill="none" stroke="#1457b8" stroke-width=".7" marker-end="url(#p1457b8)"/>', text(203, 24, "heller", 2.6, BLAU),
    text(x, 76, "Schwarz ist hier Plus", 3.2, ROT, "middle", True),
)


# 10 und 11: Lötseite
def farbe(netz):
    return NETZ.get(netz, GRUEN if netz.startswith("LED") else BLAU)


STIFTE = [p for v in (*R.values(), *LED.values(), USB.values(), Q.values(), ELKO.values()) for p in v] + [p[0] for p in POTI] + [a, b]


def loetseite(netze, blass=()):
    sel = [w for w in DRAHT if w[3] == "bottom" and netze(w[0])]
    s = Seite(True, aktiv=[p for w in sel for p in w[1:3]])
    for p in STIFTE:
        x, y = s(p)
        s.z.append(kreis(x, y, 0.95, "#d9dde2", "#555", 0.25))
    for netz, p, q, seite in DRAHT:
        if seite == "bottom" and not netze(netz) and blass and blass(netz):
            s.draht(p, q, "#8d8d8d", 0.7)
    for netz, p, q, _ in sel:
        s.draht(p, q, farbe(netz), 1.3)
    return s, sel


def enden(s, sel, versatz, g=2.5):
    for p in dict.fromkeys(p for w in sel if not w[0].startswith("LED") for p in w[1:3]):
        dx, dy = versatz.get(name(p), (0, -2.6))
        s.marke(p, dx, dy, next(farbe(w[0]) for w in sel if p in w[1:3]), g=g)


KOPFZEILE = lambda t: text(4, 6, t, 3.8, fett=True)
FUSS = zeilen(4, KOPF + TIEF + 4.5, "Lötseite, Brett über die lange Kante umgedreht: 030 rechts, Reihe A unten, Reihe X oben", 3, farbe=GRAU)
strich = lambda y, f, t, x=112: linie(x, y - 1, x + 7, y - 1, f, 1.4) + zeilen(x + 10, y, t, 2.9)

s, sel = loetseite(lambda n: n == "GND")
enden(s, sel, {"T19": (-3.6, 0), "T28": (3.6, 0), "J27": (3.4, -2), "T27": (3, 2.6), "J2": (-3.6, 0), "J29": (3.6, 0), "T24": (-2, 2.8), "W24": (-3.8, 0)})
bild("10-minus", 175, 84, KOPFZEILE("Lötseite: Minus, vier blanke Drähte"), gruppe(4, KOPF, s), FUSS,
     *[strich(20 + i * 8, SCHWARZ, f"{name(w[1])} bis {name(w[2])}") for i, w in enumerate(sorted(sel, key=lambda w: -abs(w[1][0] - w[2][0])))],
     kreis(115.5, 56, 0.95 * 1.4, "#d9dde2", "#555", 0.3), text(122, 57, "Bein eines Bauteils", 2.9), zeilen(112, 65, "Anlöten: an jedem Bein, an\njedem Drahtende und wo sich\nzwei Drähte treffen.", 2.9))

s, sel = loetseite(lambda n: n != "GND", lambda n: n == "GND")
enden(s, sel, {"M26": (3, 0), "M14": (-2.9, 0), "M15": (0, 2.2), "P15": (-2.9, 0), "M19": (0, 2.2), "O19": (-2.9, 0), "N21": (-2.8, 0), "O21": (0, -2.2), "N26": (3, 0), "N22": (1.9, -2), "S26": (3, 0), "S24": (-2.9, 0),
               "P20": (-2.8, 0.2), "S20": (-2.9, 0), "Q15": (-2.9, 0), "Q16": (2.9, 0), "R15": (-2.9, 0), "T15": (-2.9, 0), "D2": (-3, 0), "D29": (3, 0)}, 1.7)
gross, rahmen = lupe(s, (12, 12), (29, 21), 4, 92, 3.0)
paare = lambda f: [f"{name(w[1])}–{name(w[2])}" for w in sel if farbe(w[0]) == f]
umbruch = lambda l, n=2: ",\n".join(", ".join(l[i : i + n]) for i in range(0, len(l), n))
bild("11-plus", 175, 176, KOPFZEILE("Lötseite: Plus und die kurzen Stücke"), gruppe(4, KOPF, s, rahmen), FUSS, gross,
     strich(16, ROT, umbruch(paare(ROT))), strich(29, ORANGE, umbruch(paare(ORANGE))), strich(39, BLAU, umbruch(paare(BLAU))),
     strich(56, GRUEN, "je LED I–H: das lange\nBein umbiegen"), linie(112, 68, 119, 68, "#8d8d8d", 0.9), zeilen(122, 69, "Minus, schon fertig", 2.9))

# 12 Messen
s, _ = loetseite(lambda n: False, lambda n: True)
MESS = [("M26", ROT, (4, 1.1)), ("N26", BLAU, (4, -1.1)), ("S26", BLAU, (3.9, 1)), ("T26", SCHWARZ, (3.9, -1.2)), ("D2", ORANGE, (-3.6, 0)), ("R15", GRUEN, (-3.8, 0)), ("P15", ROT, (-3.8, 0))]
for m, f, (dx, dy) in MESS:
    p = (int(m[1:]), ord(m[0]) - 64)
    s.z.append(kreis(*s(p), 1.3, f, "#fff", 0.4))
    s.marke(p, dx, dy, f, g=2.7)
bild("12-messen", 108, 84, KOPFZEILE("Lötseite: hier messen"), gruppe(4, KOPF, s), FUSS.replace("umgedreht: 030 rechts, Reihe A unten, Reihe X oben", "umgedreht, Reihe A unten"))

# Übersicht: alles fertig
s = Seite()
s.fertig(neu=["vor", "rest", "isoliert", "led", "transistor", "usb", "elko", "stifte"])
t, sel = loetseite(lambda n: True)
bild("fertig", 212, 84, KOPFZEILE("Oberseite"), gruppe(4, KOPF, s), text(112, 6, "Lötseite, über die lange Kante umgedreht", 3.8, fett=True), gruppe(112, KOPF, t))
print(len(list((LICHT / "schritte").glob("*.svg"))), "Bilder in licht/schritte/")
