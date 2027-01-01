# /// script
# requires-python = ">=3.11"
# dependencies = ["trimesh", "manifold3d", "numpy", "scipy"]
# ///
"""Gegenstreifen für außen (mit Taschen für M3-Muttern), Abstandshalter für den Köcher und die zwei Scheiben für das Drehpoti.
Maße in mm, alles flach gedruckt."""

import json
from pathlib import Path
import numpy as np, trimesh

DICK, TASCHE, SW = 5.0, 2.6, 5.8  # Mutter M3: 5,5 Schlüsselweite, 2,4 hoch
d = Path(__file__).parent


def kiste(x, y, z, m=(0, 0, 0)):
    b = trimesh.creation.box([x, y, z])
    b.apply_translation(m)
    return b


def streifen(name, lang, loecher, hoch=16.0):
    weg = []
    for x in loecher:
        c = trimesh.creation.cylinder(radius=1.7, height=20, sections=40)
        c.apply_translation([x, 0, 0])
        weg.append(c)
        m = trimesh.creation.cylinder(radius=SW / 3**0.5, height=TASCHE + 1, sections=6)
        m.apply_translation([x, 0, DICK - TASCHE + (TASCHE + 1) / 2])
        weg.append(m)
    k = trimesh.boolean.difference([kiste(lang, hoch, DICK, (0, 0, DICK / 2)), *weg])
    assert k.is_watertight and len(k.split()) == 1
    k.export(d / "stl" / name)
    print(name, np.round(k.extents, 1), f"{k.volume / 1000 * 1.24:.0f} g")


HL, KO = (json.loads((d / f"{n}.json").read_text()) for n in ("halter", "koecher"))
streifen("gegenstreifen-licht.stl", 2 * HL["halb"], (-HL["loch_y"], HL["loch_y"]))

streifen("gegenstreifen-kamera.stl", KO["breit"], KO["loch_y"])
# Abstandshalter: nur beim Einbau gebraucht, darum ein dünner Rahmen. Vom Falz bis zum Köcher, das mittlere Feld ist
# zugleich die Schablone fürs Kabelloch 30 x 18
breit, hoch, steg, dick = KO["breit"], round(KO["unten"]), 5.0, 1.0
feld = breit / 2 - steg - (15 + steg)
k = trimesh.boolean.difference(
    [
        kiste(breit, hoch, dick, (0, hoch / 2, dick / 2)),
        kiste(30, 18, 20, (0, 14, 0)),
        *[kiste(feld, 18, 20, (s * (15 + steg + feld / 2), 14, 0)) for s in (-1, 1)],
    ]
)
assert k.is_watertight and len(k.split()) == 1
k.export(d / "stl/abstandshalter.stl")
print("abstandshalter.stl", np.round(k.extents, 1), f"{k.volume / 1000 * 1.24:.0f} g")
# Zwei Scheiben für das Drehpoti zum Ankleben. Die innere hat eine Aussparung für den Nippel, der das Poti gegen Verdrehen
# sichert: nach Fotos 8,3 mm neben der Achse, 1,5 mm dick, 2,9 mm breit und bis zu 3 mm lang, Spiel radial je rund
# 1 mm, in der Breite je 0,35 mm
NIPPEL, AUS = (6.5, 10.1), 3.6
k = trimesh.creation.annulus(r_min=3.65, r_max=15, height=1, sections=96)  # 7,0 mm war gedruckt zu eng fürs Gewinde M7
k.apply_translation([0, 0, 0.5])
innen = trimesh.boolean.difference([k, kiste(NIPPEL[1] - NIPPEL[0], AUS, 6, (-sum(NIPPEL) / 2, 0, 1))])
for name, k in (("scheibe-poti-innen", innen), ("scheibe-poti-aussen", k)):
    assert k.is_watertight and len(k.split()) == 1
    k.export(d / f"stl/{name}.stl")
    print(f"{name}.stl", np.round(k.extents, 1), f"{k.volume / 1000 * 1.24:.0f} g")
