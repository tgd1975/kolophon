# /// script
# requires-python = ">=3.11"
# ///
"""Zeichnet karton.svg: Scan-Karton für die StreamCam. Maße in mm, innen: x ab der Kamerawand, y ab der Mitte, z ab dem Falz unten."""

import json, math, runpy
from pathlib import Path

B, T, H, P = 350, 250, 205, 7  # Karton innen; Dicke der Pappe (geschätzt, zweiwellig)
OBEN = H + P  # Auflage = hier liegt das Buch
AX, LENS = 40, OBEN - 120  # Kamera: 40 vor der Wand, 120 unter dem Buch
FX0, FX1, FY = 5, 85, 80  # Fenster
KO = json.loads(Path(__file__).with_name("koecher.json").read_text())
UK, KH, KB, KY = (
    round(KO["unten"]),
    KO["oben"] - KO["unten"],
    KO["breit"],
    KO["koerper_y"],
)  # Köcher: Unterkante, Höhe, Breite, halbe Breite ohne Flügel
KX0, KX1 = KO["koerper_x"]
HL = json.loads(Path(__file__).with_name("halter.json").read_text())
YH = [0]  # Mitte des Lichthalters
PL = runpy.run_path(str(Path(__file__).with_name("platine.py")))
lx, lz = HL["led"]  # alle 10 LEDs sitzen gleich weit vorn und gleich hoch
LEDY = [(n - (PL["NUMMERN"] + 1) / 2) * HL["raster"] for n in PL["LED"]]


def schatten(led, kante, innen):  # so weit reicht der Schatten einer geraden Kante ins Fenster; innen: Richtung, +1 oder -1
    return max(0, (kante - led) * innen) * P / (H - lz)  # der Strahl streift die Unterkante der Pappe


SCHATTEN = {
    "zu den LEDs": schatten(lx, FX1, -1),
    "zur Kamera": schatten(lx, FX0, 1),
    "links": max(schatten(y, -FY, 1) for y in LEDY),
    "rechts": max(schatten(y, FY, -1) for y in LEDY),
}
FASE = 10  # darum ist die Kante zu den LEDs schräg: innen ist das Fenster um so viel weiter als oben
assert SCHATTEN["zu den LEDs"] + 3 <= FASE, "Schräge ohne Reserve"  # flacher als der Lichtstrahl, bei jeder Dicke
assert not any(SCHATTEN[k] for k in ("zur Kamera", "links", "rechts")), f"auch dort schräg schneiden: {SCHATTEN}"
assert FX1 + 2 * FASE < T / 2, "Schräge reicht an die Klebenaht"  # 2: wo die Pappe doppelt liegt

SZ, SYS = [round(v) for v in KO["loch_z"]], KO["loch_y"]  # Schrauben des Köchers
PAPPE, DRUCK, KAM, BUCH, INK, MASS, ROT = "#d9b483", "#f08a4b", "#4a5560", "#9cc3e6", "#222", "#1f5fa8", "#c00"
o = []


def rect(x, y, w, h, f, op=1, d=""):
    o.append(
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{f}" fill-opacity="{op}" stroke="{INK}" stroke-width="1.4" {d}/>'
    )


def text(x, y, s, a="start", c=INK, g=16, b="normal"):
    o.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{g}" text-anchor="{a}" fill="{c}" font-weight="{b}">{s}</text>')


def line(a, b, c, d, f=INK, w=1.4, e=""):
    o.append(f'<line x1="{a:.1f}" y1="{b:.1f}" x2="{c:.1f}" y2="{d:.1f}" stroke="{f}" stroke-width="{w}" {e}/>')


def poly(p, f, op=1, s=INK):
    o.append(
        '<polygon points="'
        + " ".join(f"{a:.1f},{b:.1f}" for a, b in p)
        + f'" fill="{f}" fill-opacity="{op}" stroke="{s}" stroke-width="1.3"/>'
    )


PF = 'marker-start="url(#p)" marker-end="url(#p)"'


def mh(a, b, y, s):
    line(a, y, b, y, MASS, 1.4, PF)
    text((a + b) / 2, y - 6, s, "middle", MASS, 15)


def mv(x, a, b, s, links=False):
    line(x, a, x, b, MASS, 1.4, PF)
    text(x + (-7 if links else 7), (a + b) / 2 + 5, s, "end" if links else "start", MASS, 15)


def kreuz(x, y, r=8):
    line(x - r, y, x + r, y, ROT, 2.6)
    line(x, y - r, x, y + r, ROT, 2.6)


DASH = 'stroke-dasharray="5 4"'


def huelle(X, Z, a0, a1, f0, f1, fase=0):  # Karton im Schnitt, Fenster f0..f1, bei f1 schräg, unten zugeklappt
    k = X(1) - X(0)
    for x0, x1 in ((a0 - P, a0), (a1, a1 + P)):
        rect(X(x0), Z(OBEN), P * k, (OBEN + P) * k, PAPPE)
    for x0, x1, s in ((a0 - P, f0, 0), (f1, a1 + P, fase)):
        poly([(X(x0), Z(OBEN)), (X(x1), Z(OBEN)), (X(x1), Z(H)), (X(x0 + s), Z(H))], PAPPE)
    rect(X(a0 - P), Z(0), (a1 - a0 + 2 * P) * k, P * k, PAPPE)


k = 1.25
# --- Schnitt von vorn: y nach rechts
Y = lambda v: 325 + v * k
Z = lambda v: 440 - v * k
text(60, 92, "Schnitt von vorn", g=21, b="bold")
line(Y(0), Z(LENS), Y(-80), Z(OBEN), "#d33", 1.3, DASH)
line(Y(0), Z(LENS), Y(80), Z(OBEN), "#d33", 1.3, DASH)
huelle(Y, Z, -B / 2, B / 2, -FY, FY)
rect(Y(-115), Z(OBEN) - 38, 230 * k, 38, BUCH)
text(Y(0), Z(OBEN) - 14, "← Buch frei verschieben →", "middle")
rect(Y(-KB / 2), Z(KO["oben"]), KB * k, KH * k, DRUCK, 0.45)
rect(Y(-KY), Z(KO["koerper_oben"]), 2 * KY * k, (KO["koerper_oben"] - UK) * k, DRUCK)
poly(
    [
        (Y(a), Z(b))
        for a, b in ((-21, LENS - 30), (21, LENS - 30), (21, LENS - 29), (29, LENS), (-29, LENS), (-21, LENS - 29))
    ],
    KAM,
)
rect(Y(-11), Z(LENS), 22 * k, 3 * k, "#4f8f96")
for c in YH:  # Lichthalter an der Vorderwand, liegt vor der Schnittebene
    h2 = HL["halb"]
    rect(Y(c - h2), Z(HL["ok"]), 2 * h2 * k, HL["ok"] * k, DRUCK, 0.18, DASH)
line(Y(-B / 2), Z(UK), Y(B / 2), Z(UK), MASS, 1, 'stroke-dasharray="3 3"')
mv(Y(130), Z(UK), Z(0), f"{UK:.0f}")
text(Y(-172), Z(UK) + 17, f"Köcher ab {UK}", "start", MASS, 13)
rect(Y(-15), Z(23), 30 * k, 18 * k, "#fff")
text(Y(-172), Z(HL["ok"]) - 8, "Lichthalter (vorn)", "start", "#6b2f0c", 13)
mv(Y(-B / 2) - 32, Z(H), Z(0), "205", True)
mh(Y(-B / 2), Y(B / 2), Z(OBEN) - 52, "350 innen")
mv(Y(60), Z(OBEN), Z(LENS), "120")
line(Y(30), Z(LENS), Y(64), Z(LENS), MASS, 1, 'stroke-dasharray="3 3"')
# --- Schnitt von der Seite: x nach rechts
X = lambda v: 640 + v * k
text(630, 92, "Schnitt von der Seite", g=21, b="bold")
vd = 120 * math.tan(math.radians(20.6))
line(X(AX), Z(LENS), X(AX - vd), Z(OBEN), "#d33", 1.3, DASH)
line(X(AX), Z(LENS), X(AX + vd), Z(OBEN), "#d33", 1.3, DASH)
huelle(X, Z, 0, T, FX0, FX1, FASE)
rect(X(-30), Z(OBEN) - 38, 215 * k, 38, BUCH)
text(X(77), Z(OBEN) - 14, "Buch", "middle")
rect(X(0), Z(KO["oben"]), 4 * k, KH * k, DRUCK)
rect(X(4), Z(KO["koerper_oben"]), (KX0 - 4) * k, (KO["koerper_oben"] - UK) * k, DRUCK, 0.5)
rect(X(KX0), Z(KO["koerper_oben"]), (KX1 - KX0) * k, (KO["koerper_oben"] - UK) * k, DRUCK)
poly(
    [
        (X(AX + a), Z(LENS + b))
        for a, b in (
            (-18, -61),
            (18, -61),
            (21, -57),
            (21, -28.5),
            (24, -1),
            (23, 0),
            (-23, 0),
            (-24, -1),
            (-21, -28.5),
            (-21, -57),
        )
    ],
    KAM,
)
rect(X(AX - 11), Z(LENS), 22 * k, 3 * k, "#4f8f96")
rect(X(AX - 4.3), Z(LENS - 61), 8.6 * k, 5 * k, "#2b3238")
rect(X(-P) - 1, Z(23), P * k + 2, 18 * k, "#fff")
o.append(
    f'<path d="M{X(AX)} {Z(LENS - 66)} Q{X(AX)} {Z(13)} {X(AX - 16)} {Z(13)} H{X(-34)}" fill="none" stroke="#111" stroke-width="4.5"/>'
)
text(X(-36), Z(13) - 12, "Kabel", "middle", g=13)
t = math.tan(math.radians(HL["neigung"]))
kante = (FX1, H)
trifft = lambda w: lx - (OBEN - lz) * math.tan(math.radians(w))
poly([(X(lx), Z(lz)), (X(FX1), Z(OBEN)), (X(FX0), Z(OBEN)), (X(FX0), Z(H))], "#ffe98a", 0.45, "#d8b93a")
line(X(lx), Z(lz), X(trifft(HL["neigung"])), Z(OBEN), "#b8860b", 1.6, 'stroke-dasharray="9 3 2 3"')
rect(X(T - 3), Z(HL["ok"]), 3 * k, HL["ok"] * k, DRUCK)
for z in HL["loch_z"]:
    rect(X(T + P), Z(z + 8), 5 * k, 16 * k, DRUCK)
    line(X(T - 7), Z(z), X(T + P + 7), Z(z), "#555", 3)
for z in SZ:
    rect(X(-P - 5), Z(z + 8), 5 * k, 16 * k, DRUCK)
    line(X(-P - 7), Z(z), X(7), Z(z), "#555", 3)
ux, uz = (HL["platine"][3][i] + (HL["platine"][2][i] - HL["platine"][3][i]) / 3 for i in (0, 1))  # Buchse, ein Drittel über der Unterkante
o.append(
    f'<path d="M{X(ux)} {Z(uz)} C{X(188)} {Z(uz + 12)} {X(190)} {Z(4)} {X(150)} {Z(4)} H{X(-34)}" fill="none" stroke="#8a2be2" stroke-width="3.5"/>'
)
text(X(112), Z(4) - 9, "USB-Kabel der LEDs", "middle", "#6a1fb0", 13)
poly([(X(a), Z(b)) for a, b in HL["rippe"]], DRUCK)
poly([(X(a), Z(b)) for a, b in HL["platine"]], "#2f9e5b")
o.append(f'<circle cx="{X(lx):.1f}" cy="{Z(lz):.1f}" r="4" fill="#fff6c0" stroke="{INK}"/>')
text(X(FX1 + 27), Z(H) + 16, "schräg, siehe Einzelheit", "start", ROT, 13)
text(X(165), Z(lz) - 16, "10 LEDs", "middle", "#6b2f0c", 14)
line(X(0), Z(UK), X(T), Z(UK), MASS, 1, 'stroke-dasharray="3 3"')
mh(X(0), X(T), Z(OBEN) - 52, "250 innen")
# --- Anzeichnen: Karton offen nach oben, Wände nach außen geklappt
m = 0.92
nx, ny = 1190, 112 + H * m
U = lambda y: nx + (y + B / 2) * m
V = lambda x: ny + x * m  # Boden 0..250; negativ = Kamerawand, darüber = Vorderwand
text(1055, 92, "Innen anzeichnen (lange Wände aufgeklappt)", g=17, b="bold")
rect(U(-B / 2), V(0), B * m, T * m, PAPPE, 0.9)
for v in (-H, T):
    rect(U(-B / 2), V(v), B * m, H * m, PAPPE, 0.55)
text(U(0), V(195), "Boden", "middle", "#4d3810", 17, "bold")
text(U(0), V(195) + 20, "(wird zur Auflage)", "middle", "#4d3810", 14)
text(U(-B / 2) + 10, V(0) - 12, "Kamerawand", "start", "#4d3810", 14)
text(U(-B / 2) + 10, V(T) + 22, "Vorderwand", "start", "#4d3810", 14)
rect(U(-FY), V(FX0), 2 * FY * m, (FX1 - FX0) * m, "#fff")
text(U(0), V(45) - 3, "ausschneiden", "middle", ROT, 15)
text(U(0), V(45) + 16, f"160 × {FX1 - FX0}", "middle", ROT, 15)
rect(U(-FY), V(FX1), 2 * FY * m, FASE * m, ROT, 0.35)
text(U(0), V(FX1) + 44, f"rot: Kante schräg, innen {FASE} weiter", "middle", ROT, 14)
mh(U(-B / 2), U(-FY), V(FX1) + 22, "95")
mh(U(FY), U(B / 2), V(FX1) + 22, "95")
mv(U(FY) + 14, V(FX1), V(0), f"{FX1}")
h = [H - v for v in SZ]  # die untere Reihe zuerst
g = H - UK
rect(U(-KB / 2), V(-g), KB * m, KH * m, DRUCK, 0.4, DASH)
text(U(0), V(-sum(h) / 2) + 5, "Köcher", "middle", "#6b2f0c", 13)
kk = [-B / 2, *SYS, B / 2]
for y in SYS:
    for v in h:
        kreuz(U(y), V(-v), 6)
    line(U(y), V(-h[0]), U(y), V(-h[1]) + 44, MASS, 1, 'stroke-dasharray="3 3"')
for a, b in zip(kk, kk[1:]):
    mh(U(a), U(b), V(-h[1]) + 46, f"{b - a:.0f}")
for q, v in ((16, h[1]), (56, h[0])):
    mv(U(-B / 2) - q, V(-v), V(0), f"{v:.0f}", True)
    line(U(-B / 2) - q - 6, V(-v), U(SYS[0]), V(-v), MASS, 1, 'stroke-dasharray="3 3"')
rect(U(-15), V(-H + 5), 30 * m, 18 * m, "#fff")
text(U(20), V(-H + 5) + 13, "Kabelloch 30 × 18", g=12)
ly = [-HL["loch_y"], HL["loch_y"]]
hz = [H - v for v in sorted(HL["loch_z"], reverse=True)]
rect(U(-HL["halb"]), V(T + H - HL["ok"]), 2 * HL["halb"] * m, HL["ok"] * m, DRUCK, 0.4, DASH)
text(U(0), V(T + H - HL["ok"] / 2) + 5, "Lichthalter", "middle", "#6b2f0c", 13)
for v in hz:
    for y in ly:
        kreuz(U(y), V(T + v), 7)
for y in ly:
    line(U(y), V(T + hz[0]), U(y), V(T + hz[0]) - 26, MASS, 1, 'stroke-dasharray="3 3"')
kl = [-B / 2, *ly, B / 2]
for a, b in zip(kl, kl[1:]):
    mh(U(a), U(b), V(T + hz[0]) - 22, f"{b - a:.0f}")
for q, v in ((16, hz[0]), (56, hz[1])):
    mv(U(-B / 2) - q, V(T), V(T + v), f"{v:.0f}", True)
    line(U(-B / 2) - q - 6, V(T + v), U(ly[0]), V(T + v), MASS, 1, 'stroke-dasharray="3 3"')
# Vorschlag fürs Drehpoti: in der Vorderwand links neben dem Lichthalter, die USB-Buchse sitzt rechts
py, pv = -105, H - 40
o.append(f'<circle cx="{U(py):.1f}" cy="{V(T + pv):.1f}" r="{15 * m:.1f}" fill="{DRUCK}" fill-opacity=".4" stroke="{INK}" {DASH}/><circle cx="{U(py):.1f}" cy="{V(T + pv):.1f}" r="{10 * m:.1f}" fill="#fff" stroke="{ROT}" stroke-width="2"/>')
for dy, t in ((-2, "Poti"), (12, "Ø 20")):
    text(U(py) - 15 * m - 5, V(T + pv) + dy, t, "end", "#6b2f0c", 12)
# --- Text
for i, (f, t) in enumerate(
    [
        (PAPPE, "1 Karton 350 × 250 × 205, umgedreht: der verklebte Boden ist oben, unten zuklappen"),
        (DRUCK, "Köcher und Lichthalter, je 4 Schrauben M3 × 20, außen Gegenstreifen mit Muttern"),
        (
            "#2f9e5b",
            "1 Leuchtleiste mit 10 LEDs auf einem Lochbrett 90 × 70, 4 Schrauben M3 × 8 in den Ecklöchern",
        ),
        (KAM, "StreamCam ohne Halterung, Linse nach oben"),
    ]
):
    rect(60, 520 + i * 29, 22, 17, f)
    text(92, 534 + i * 29, t)
text(
    60,
    655,
    f"Rote Kreuze: 8 Löcher für M3. Abstandshalter: {UK} hoch, vom Falz bis zum Köcher; sein Ausschnitt ist die Schablone fürs Kabelloch.",
    c=ROT,
    g=15,
)
text(
    60,
    679,
    f"Ist der Karton innen nicht genau {H} hoch, ab Falz messen: Köcher {SZ[0]} und {SZ[1]}, Lichthalter {min(HL['loch_z']):.0f} und {max(HL['loch_z']):.0f}. Pappe mit {P} angenommen.",
    c=ROT,
    g=15,
)
# --- Einzelheit: die schräge Kante im Schnitt von der Seite
n = 14
DX = lambda v: 60 + (v - 70) * n
DZ = lambda v: 800 + (OBEN - v) * n
text(60, 732, "Einzelheit: Fensterkante zu den LEDs (vergrößert)", g=21, b="bold")
rect(DX(70), DZ(OBEN) - 30, 36 * n, 30, BUCH)
text(DX(73), DZ(OBEN) - 10, "Buch")
poly([(DX(FX1), DZ(OBEN)), (DX(106), DZ(OBEN)), (DX(106), DZ(H)), (DX(FX1 + FASE), DZ(H))], PAPPE)
o.append(
    f'<polygon points="{DX(FX1)},{DZ(OBEN)} {DX(FX1)},{DZ(H)} {DX(FX1 + FASE)},{DZ(H)}" fill="none" stroke="{ROT}" stroke-width="1.6" {DASH}/>'
)
text(DX(FX1) + 8, DZ(H) - 10, "Keil weg", c=ROT, g=14)
strahl = lambda x: (lx - x) / (OBEN - lz)  # so weit läuft der Strahl, der oben bei x ankommt, je mm Tiefe nach außen
sx = SCHATTEN["zu den LEDs"]
LICHTLINIE = 'stroke-dasharray="9 3 2 3"'
TIEF = 8.5  # so weit nach unten sind die Lichtstrahlen gezeichnet
line(DX(FX1 + TIEF * strahl(FX1)), DZ(OBEN - TIEF), DX(FX1), DZ(OBEN), "#b8860b", 2, LICHTLINIE)
line(DX(FX1 - sx + TIEF * strahl(FX1 - sx)), DZ(OBEN - TIEF), DX(FX1 - sx), DZ(OBEN), "#777", 1.6, DASH)
text(DX(FX1) - 8, DZ(H) + 24, "Licht der LEDs →", "end", "#7a5a06", 14)
mh(DX(FX1 - sx), DX(FX1), DZ(OBEN) - 38, f"{sx:.0f}")
text(DX(FX1) + 12, DZ(OBEN) - 39, "Schatten bei gerader Kante", c=MASS, g=14)
text(DX(71), DZ(H) - 30, "← Fenster, zur Kamera", g=14)
mh(DX(FX1), DX(FX1 + FASE), DZ(H) + 30, f"{FASE}")
for v in (FX1, FX1 + FASE):
    line(DX(v), DZ(H), DX(v), DZ(H) + 36, MASS, 1, 'stroke-dasharray="3 3"')
mv(DX(106) + 16, DZ(OBEN), DZ(H), f"{P}")
winkel = math.atan2(P, FASE)  # Schräge gegen die Auflage
r = 7.5 * n
o.append(
    f'<path d="M{DX(FX1) + r:.1f} {DZ(OBEN):.1f} A{r} {r} 0 0 1 {DX(FX1) + r * math.cos(winkel):.1f} {DZ(OBEN) + r * math.sin(winkel):.1f}" fill="none" stroke="{MASS}" stroke-width="1.4"/>'
)
text(DX(FX1) + r + 8, DZ(OBEN) + 28, f"{math.degrees(winkel):.0f}°", c=MASS, g=15)
for i, t in enumerate(
    [
        f"Oben bleibt das Fenster 160 × {FX1 - FX0}: Auflage und Spiegelbild der LEDs ändern sich nicht.",
        f"Innen ist es zu den LEDs hin {FASE} weiter. So bleibt das Licht auch bei ungenauem Schnitt frei.",
        "Zur Kamera, links und rechts wirft die Kante keinen Schatten, dort gerade schneiden.",
        "Liegt die Pappe doppelt, im selben Winkel durch beide Lagen.",
    ]
):
    text(780, 800 + i * 29, t)
Path(__file__).with_name("karton.svg").write_text(
    f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1640 960" width="1640" height="960" font-family="DejaVu Sans, sans-serif"><defs><marker id="p" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 1L10 5L0 9z" fill="{MASS}"/></marker></defs><rect width="1640" height="960" fill="#fff"/>'''
    + '<text x="60" y="48" font-size="27" font-weight="bold" fill="#222">Scan-Karton für die StreamCam (Maße in mm)</text>'
    + "".join(o)
    + "</svg>"
)
print("Schatten gerader Kanten:", {k: round(v, 1) for k, v in SCHATTEN.items()}, f"| Schräge {FASE} auf {P}")
print(
    "Löcher: Kamerawand",
    [round(y + B / 2, 1) for y in SYS],
    "ab Boden",
    h,
    "| Vorderwand",
    [round(y + B / 2, 1) for y in ly],
    "ab Boden",
    hz,
)
