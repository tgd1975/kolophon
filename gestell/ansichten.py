# /// script
# requires-python = ">=3.11"
# dependencies = ["trimesh", "manifold3d", "shapely", "numpy", "mapbox-earcut", "networkx", "scipy"]
# ///
"""Zeichnet die Druckteile für TEILE.md als Strichbilder nach teile/: schräg gesehen, verdeckte Kanten fehlen, Buchstaben
verweisen auf die Erklärung. Die Körper kommen aus koecher.py, halter.py und stl/. Maße in mm, x ab der Kamerawand."""

import contextlib, io, math, runpy
from pathlib import Path
import numpy as np, trimesh
from shapely import STRtree
from shapely.geometry import LineString, Polygon
from shapely.ops import linemerge, unary_union

d = Path(__file__).parent
DRUCK, KAM, GRUEN, LED, METALL, BLAUER = (240, 138, 75), (96, 110, 124), (70, 170, 110), (255, 240, 170), (170, 176, 182), (80, 130, 210)
INK, BLAU, LICHT = "#222", "#1f5fa8", np.array([0.35, 0.2, 0.9])


def bild(name, koerper, marken, az, el, px=3.2, achsen=()):
    """koerper: (Netz, Farbe); marken: (Buchstabe, Punkt im Raum, Versatz im Bild in Pixel); achsen: Paare von Punkten"""
    az, el = math.radians(az), math.radians(el)
    hin = np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)])  # zum Betrachter
    rechts = np.array([-math.sin(az), math.cos(az), 0])
    B = np.array([rechts, np.cross(hin, rechts), hin])
    licht = LICHT[0] * rechts + LICHT[1] * hin + LICHT[2] * np.array([0, 0, 1])
    licht /= np.linalg.norm(licht)
    flaechen = []  # (Vieleck, Ebene, Farbe)
    for m, farbe in koerper:
        for dreieck, n in zip(m.triangles, m.face_normals):
            if n @ hin < 1e-5:
                continue
            p = dreieck @ B.T
            poly = Polygon(p[:, :2])
            if poly.area > 1e-6:
                ton = round(0.78 + 0.22 * max(0, n @ licht), 2)
                ebene = np.linalg.solve(np.c_[p[:, :2], np.ones(3)], p[:, 2])
                flaechen.append((poly, ebene, tuple(int(c * ton) for c in farbe)))
    baum = STRtree([f[0] for f in flaechen])
    tiefe = lambda e, q: e[0] * q.x + e[1] * q.y + e[2]
    toene = {}
    for i, (poly, ebene, farbe) in enumerate(flaechen):
        davor = []
        for j in baum.query(poly):
            s = poly.intersection(flaechen[j][0]) if j != i else None
            if s is not None and s.area > 1e-6:
                q = s.representative_point()
                if tiefe(flaechen[j][1], q) > tiefe(ebene, q) + 1e-3:
                    davor.append(flaechen[j][0])
        rest = poly.difference(unary_union(davor)) if davor else poly
        # eine Spur größer, damit zwischen den Dreiecken keine hellen Fugen bleiben
        toene.setdefault(farbe, []).extend(
            g.buffer(0.03, quad_segs=1) for g in getattr(rest, "geoms", [rest]) if g.area > 1e-6
        )
    linien = []
    for m, _ in koerper:
        vorn = m.face_normals @ hin > 1e-5
        for (f, g), winkel, kante in zip(m.face_adjacency, m.face_adjacency_angles, m.face_adjacency_edges):
            if not (vorn[f] or vorn[g]) or (winkel < 0.35 and vorn[f] == vorn[g]) or winkel < 1e-3:
                continue
            p = m.vertices[kante] @ B.T
            strecke = LineString(p[:, :2])
            if strecke.length < 1e-3:
                continue
            davor = []
            for j in baum.query(strecke):
                s = strecke.intersection(flaechen[j][0])
                if s.length > 1e-4:
                    q = s.interpolate(0.5, normalized=True)
                    t = strecke.project(q) / strecke.length
                    if tiefe(flaechen[j][1], q) > p[0, 2] * (1 - t) + p[1, 2] * t + 0.02:
                        davor.append(flaechen[j][0].buffer(1e-4))
            rest = strecke.difference(unary_union(davor)) if davor else strecke
            linien += [g for g in getattr(rest, "geoms", [rest]) if g.length > 0.05]
    linien = linemerge(linien)
    eben = lambda p: (B @ np.array(p, float))[:2]
    alle = unary_union([f[0] for f in flaechen]).bounds
    punkte = [(eben(p) * [px, -px], np.array(v)) for _, p, v in marken]
    xs = [alle[0] * px, alle[2] * px, *[a[0] + v[0] + s for a, v in punkte for s in (-16, 16)]]
    ys = [-alle[1] * px, -alle[3] * px, *[a[1] + v[1] + s for a, v in punkte for s in (-16, 16)]]
    x0, y0, b, h = min(xs) - 12, min(ys) - 12, max(xs) - min(xs) + 24, max(ys) - min(ys) + 24
    pt = lambda c: f"{c[0] * px - x0:.1f} {-c[1] * px - y0:.1f}"
    o = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {b:.0f} {h:.0f}" width="{b:.0f}" height="{h:.0f}" font-family="DejaVu Sans, sans-serif">',
        f'<rect width="{b:.0f}" height="{h:.0f}" fill="#fff"/>',
    ]
    for p, q in achsen:
        o.append(f'<path d="M{pt(eben(p))}L{pt(eben(q))}" stroke="{INK}" stroke-width="1" stroke-dasharray="9 3 2 3"/>')
    for farbe, teile in sorted(toene.items()):
        f = unary_union(teile)
        weg = "".join(
            "M" + "L".join(pt(c) for c in ring.coords[:-1]) + "Z"
            for g in getattr(f, "geoms", [f])
            for ring in (g.exterior, *g.interiors)
        )
        o.append(f'<path d="{weg}" fill="#{"%02x%02x%02x" % farbe}" fill-rule="evenodd"/>')
    weg = "".join("M" + "L".join(pt(c) for c in l.coords) for l in getattr(linien, "geoms", [linien]))
    o.append(f'<path d="{weg}" fill="none" stroke="{INK}" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>')
    for (buchstabe, _, _), (a, v) in zip(marken, punkte):
        (ax, ay), (mx, my) = a - [x0, y0], a + v - [x0, y0]
        o.append(f'<path d="M{ax:.1f} {ay:.1f}L{mx:.1f} {my:.1f}" stroke="{BLAU}" stroke-width="1.6"/>')
        o.append(f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="3.2" fill="{BLAU}"/>')
        o.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="14" fill="#fff" stroke="{BLAU}" stroke-width="1.6"/>')
        o.append(
            f'<text x="{mx:.1f}" y="{my + 6:.1f}" font-size="17" font-weight="bold" text-anchor="middle" fill="{BLAU}">{buchstabe}</text>'
        )
    (d / "teile" / f"{name}.svg").write_text("\n".join(o) + "\n</svg>\n")
    print(f"teile/{name}.svg {b:.0f} × {h:.0f}")


def lade(name):  # die Körper in Einbaulage
    with contextlib.redirect_stdout(io.StringIO()):
        return runpy.run_path(str(d / f"{name}.py"))


def streifen(name, x, z, aussen):  # Gegenstreifen an die Wand stellen; aussen: Richtung von der Wand weg
    m = trimesh.load(d / "stl" / f"{name}.stl")
    T = np.eye(4)
    T[:3, :3] = np.array([[0, 0, aussen], [1, 0, 0], [0, aussen, 0]])  # Taschen für die Muttern nach außen
    m.apply_transform(T)
    m.apply_translation([x, 0, z])
    return m


def stift(p, q, r):
    return trimesh.creation.cylinder(radius=r, segment=[p, q], sections=40)


K, H = lade("koecher"), lade("halter")
koecher, kamera = K["k"].copy(), K["kam"].copy()
koecher.apply_translation([0, 0, K["UNTEN"]])
ob, b, vorn = K["KOERPER_OBEN"], K["b"], K["ACHSE"] + K["b"]
lz = [K["mitte"] - K["REIHEN"] / 2, K["mitte"] + K["REIHEN"] / 2]

bild(
    "koecher",
    [(koecher, DRUCK)],
    [
        ("A", (K["ACHSE"] - 2, -17, K["Z0"]), (-150, 70)),
        ("B", (K["ACHSE"], -b + K["WAND"] - 1.4, ob - 3), (-150, 10)),
        ("C", (vorn, K["KABEL"] / 2, ob - 14), (-10, 120)),
        ("D", (4, K["LOCH"], K["mitte"] + 6), (110, 10)),
        ("E", (4, -K["FLUEGEL"] + 5, K["OBEN"] - 6), (-60, -40)),
    ],
    az=35,
    el=48,
)
aussen = -45
bild(
    "koecher-eingebaut",
    [
        (koecher, DRUCK),
        (kamera, KAM),
        *[(streifen("gegenstreifen-kamera", aussen, z, -1), DRUCK) for z in lz],
    ],
    [
        ("1", (vorn, 12, ob - 20), (90, 50)),
        ("2", (aussen, 0, lz[1] + 4), (-30, -90)),
        ("2", (aussen, 46, lz[0]), (30, 80)),
        ("K", (K["ACHSE"] + 15, 10, K["LINSE"]), (-60, -70)),
    ],
    az=35,
    el=28,
    px=2.8,
    achsen=[((aussen, y, z), (20, y, z)) for y in (-K["LOCH"], K["LOCH"]) for z in lz],
)
g = trimesh.load(d / "stl/gegenstreifen-kamera.stl")
bild("gegenstreifen-kamera", [(g, DRUCK)], [("A", (K["LOCH"], 0, 2), (60, -50))], az=-65, el=40)
a = trimesh.load(d / "stl/abstandshalter.stl")
bild("abstandshalter", [(a, DRUCK)], [("A", (15, 12, 1), (110, -40)), ("B", (-35, 26, 1), (-20, -50))], az=-65, el=45)

halter, platine, MITTE, AUF, N = H["k"], H["platine"], H["MITTE"], H["AUF"], H["N"]
auf = lambda s, y, n: np.array([*(MITTE + AUF * s + N * n), y])[[0, 2, 1]]
wand = H["xi"]
bild(
    "halter",
    [(halter, DRUCK)],
    [
        ("A", auf(18, -H["PB"] / 2 + 3, 0), (-110, -50)),
        ("B", auf(H["ECKE_S"][0], H["ECKE_Y"], 0), (-60, 60)),
        ("B", auf(H["ECKE_S"][1], H["ECKE_Y"], 0), (-90, -20)),
        ("C", (wand, -H["LOCH_Y"], H["OK"] / 2), (80, 10)),
        ("D", (wand + 1.5, 0, H["STEG"]), (0, 70)),
    ],
    az=215,
    el=30,
)
leds = [
    stift(auf(H["reihe"](9.5), (n - 15.5) * H["R"], 1.6), auf(H["reihe"](9.5), (n - 15.5) * H["R"], 7), 1.5) for n in range(2, 30, 3)
]
aussen = H["WAND"] + 45
ecken = [(s * H["ECKE_Y"], e) for s in (-1, 1) for e in H["ECKE_S"]]
platinenschrauben = [stift(auf(e, y, 1.6), auf(e, y, 4), 3) for y, e in ecken]
usb = H["usb"][0].copy()  # bei 030, von innen gesehen rechts
usb.apply_translation([0, -2 * usb.centroid[1], 0])
elko = stift(auf(H["reihe"](19.5), -4.5 * H["R"], 1.6), auf(H["reihe"](19.5), -4.5 * H["R"], 12.6), 2.5)  # bei S20 und T20
oben, unten = streifen("gegenstreifen-licht", aussen, H["LOCH_Z"][1], 1), streifen("gegenstreifen-licht", aussen, H["LOCH_Z"][0], 1)
bild(
    "halter-eingebaut",
    [
        (halter, DRUCK),
        (platine, GRUEN),
        (usb, KAM),
        (elko, BLAUER),
        *[(l, LED) for l in leds],
        *[(s, METALL) for s in platinenschrauben],
        (oben, DRUCK),
        (unten, DRUCK),
    ],
    [
        ("4", (H["UNTEN"][0], H["ECKE_Y"], 5), (-30, 80)),
        ("5", (aussen, -40, H["LOCH_Z"][0]), (60, 50)),
        ("5", (aussen, -40, H["LOCH_Z"][1] + 6), (10, -70)),
        ("P", auf(-25, 0, 1.6), (-30, 80)),
        ("S", auf(H["ECKE_S"][0], -H["ECKE_Y"], 4), (40, 110)),
        ("U", auf(H["reihe"](16.5), -35, 9), (150, 40)),
    ],
    az=215,
    el=30,
    px=2.6,
    achsen=[((wand, y, z), (aussen, y, z)) for y in (-H["LOCH_Y"], H["LOCH_Y"]) for z in H["LOCH_Z"]],
)

# fertig zusammengebaut, statt der Kartonwand bleibt ein Spalt von 7 mm
wa, pappe = H["WAND"], 7.0
ab = wa + pappe  # hier beginnen die Gegenstreifen


def quer(x0, x1, y, z, r, ecken=40):  # Zylinder oder Mutter quer durch die Wand
    c = trimesh.creation.cylinder(radius=r, height=x1 - x0, sections=ecken)
    c.apply_transform(np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1.0]]))  # Ecken wie in der Tasche
    c.apply_translation([(x0 + x1) / 2, y, z])
    return c


schrauben = []  # M3 x 20: Kopf und Beilagscheibe innen, Mutter in der Tasche außen
for y, z in [(y, z) for y in (-H["LOCH_Y"], H["LOCH_Y"]) for z in H["LOCH_Z"]]:
    schrauben += [
        quer(wand - 2.9, wand - 0.5, y, z, 3),
        quer(wand - 0.5, wand, y, z, 3.5),
        quer(wand, wand + 19.5, y, z, 1.5),
        quer(ab + 2.4, ab + 4.8, y, z, 5.5 / 3**0.5, 6),
    ]
ganz = [
    (halter, DRUCK),
    (platine, GRUEN),
    (usb, KAM),
    (elko, BLAUER),
    *[(l, LED) for l in leds],
    *[(s, METALL) for s in (*platinenschrauben, *schrauben)],
    (streifen("gegenstreifen-licht", ab, H["LOCH_Z"][1], 1), DRUCK),
    (streifen("gegenstreifen-licht", ab, H["LOCH_Z"][0], 1), DRUCK),
]
bild(
    "halter-gesamt-innen",
    ganz,
    [
        ("4", (H["UNTEN"][0], H["ECKE_Y"], 5), (-30, 80)),
        ("5", (ab + 2, -H["halb"], H["LOCH_Z"][0] - 5), (60, 30)),
        ("5", (ab + 2, 20, H["LOCH_Z"][1] + 8), (30, -70)),
        ("P", auf(-25, 0, 1.6), (-30, 110)),
        ("S", auf(H["ECKE_S"][0], -H["ECKE_Y"], 4), (30, 120)),
        ("U", auf(H["reihe"](16.5), -35, 9), (95, 95)),
        ("C", auf(H["reihe"](19.5), -4.5 * H["R"], 12), (10, 150)),
        ("M", (wand - 2.9, -H["LOCH_Y"], H["LOCH_Z"][1]), (90, -10)),
    ],
    az=215,
    el=30,
    px=3,
)
bild(
    "halter-gesamt-aussen",
    ganz,
    [
        ("5", (ab + 5, 0, H["LOCH_Z"][0]), (-20, 90)),
        ("5", (ab + 5, 0, H["LOCH_Z"][1]), (-60, -90)),
        ("M", (ab + 10, -H["LOCH_Y"], H["LOCH_Z"][1]), (-80, -50)),
    ],
    az=-35,
    el=25,
    px=3,
)
g = trimesh.load(d / "stl/gegenstreifen-licht.stl")
bild("gegenstreifen-licht", [(g, DRUCK)], [("A", (H["LOCH_Y"], 0, 2), (60, -50))], az=-65, el=40, px=2.8)
g, h = trimesh.load(d / "stl/scheibe-poti-innen.stl"), trimesh.load(d / "stl/scheibe-poti-aussen.stl")
bild("scheibe-poti-innen", [(g, DRUCK)], [("A", (-8.3, 0, 2), (-50, -40))], az=-65, el=40)
bild("scheibe-poti-aussen", [(h, DRUCK)], [], az=-65, el=40)


# Drehpoti, auseinandergezogen: x zeigt aus dem Karton hinaus, Anschlüsse nach unten, der Nippel von außen gesehen links
def quader(x0, x1, y0, y1, z0, z1):
    b = trimesh.creation.box([x1 - x0, y1 - y0, z1 - z0])
    b.apply_translation([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
    return b


def scheibe(m, x):  # aufstellen: die Aussparung bleibt bei -y
    m = m.copy()
    m.apply_transform(np.array([[0, 0, 1, x], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1.0]]))
    return m


PAPPE, LEITER, SCHWARZ, WEISS, GRAU = (222, 184, 135), (150, 80, 45), (50, 50, 50), (250, 250, 250), (150, 150, 150)
pappe = trimesh.boolean.difference([quader(64, 71, -21, 21, -21, 21), quer(60, 75, 0, 0, 10)])
bild(
    "poti-eingebaut",
    [
        (quer(-10, -2, 0, 0, 8.4), METALL),
        (quader(-2, -0.5, -8.2, 8.2, -14, 0), LEITER),
        *[(quader(-3.5, -2, y - 1, y + 1, -17, -11), f) for y, f in ((-5, GRAU), (0, WEISS), (5, SCHWARZ))],
        (quer(-0.5, 7.5, 0, 0, 3.5), METALL),
        (quer(7.5, 17.5, 0, 0, 3.1), METALL),
        (quader(-0.5, 2.8, -9, -7.5, -1.45, 1.45), METALL),
        (scheibe(g, 23), DRUCK),
        (trimesh.boolean.difference([quer(41, 43, 0, 0, 5.8, 6), quer(38, 46, 0, 0, 3.5)]), METALL),
        (pappe, PAPPE),
        (scheibe(h, 89), DRUCK),
    ],
    [
        ("R", (-6, -8, 2), (-40, -50)),
        ("N", (1.5, -9, 0), (-20, 90)),
        ("6", (25, -11, 8), (-10, -60)),
        ("M", (43, -3, 4), (-10, -85)),
        ("K", (71, -15, 15), (-10, -70)),
        ("7", (91, 0, 11), (40, -60)),
    ],
    az=-58,
    el=20,
    px=4,
    achsen=[((17.5, 0, 0), (103, 0, 0))],
)
