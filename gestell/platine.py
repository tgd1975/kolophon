# /// script
# requires-python = ">=3.11"
# ///
"""Lötplan der Leuchtleiste auf einem Lochbrett 7 × 9 cm, 24 × 30 Löcher, ein Lötauge je Loch.

    uv run --script gestell/platine.py            # schreibt licht/hardware/boards/main.toml
    uv run --script gestell/platine.py --bilder   # nach „edakit perfboard“ und „edakit schematic draw“ in licht/:
                                                  # Lötbilder mit der Beschriftung des Bretts, Schaltplan

Gerechnet wird quer: Reihe A an der Wand, Nummer 1 links, Buchse rechts, von oben gesehen. Auf dem Brett stehen Buchstaben
für die Reihen und Nummern 001 bis 030 für die Spalten. edakit benennt umgekehrt, deshalb tauscht --bilder die Beschriftung.
"""

import json, re, sys
from pathlib import Path

LICHT = Path(__file__).resolve().parent / "licht"
NUMMERN, REIHEN = 30, 24
PLUS, LED_PLUS, MINUS = "R", "M", "L"  # Reihen: Plusleitung, langes Bein der LEDs, Minusleitung mit dem kurzen Bein
LED = range(2, 30, 3)  # 10 LEDs, genau in der Mitte des Bretts
USB = 26  # Nummer, in der die Stiftleiste der USB-C-Platine steckt, Reihe B (VUSB) bis I (GND)

TEXTE = {
    "Scan-Licht on a perfboard": "Leuchtleiste auf dem Lochbrett 7 × 9 cm",
    "top view – component side, A1 at the top left": "Oberseite, wo die Bauteile sitzen. Kante A kommt zur Wand",
    "bottom side – seen through the board from above, in the orientation of the top view": "Unterseite, von oben durch das Brett gesehen",
    "VLED U5–U18": "E21–R21",
    "Lochraster, a pad per hole, 30 × 24 holes (76.2 × 61.0 mm) – edakit perfboard": "24 × 30 Löcher, ohne den Rand des Bretts gezeichnet",
    "LED: flat side = cathode, + = anode (long lead).": "LED: + ist das lange Bein, die flache Seite ist Minus.",
    "Parts as seen from above; insulated wires in their colour, entering the board at the dots. The bridges are in the "
    "bottom view.": "Langer Draht E21–R21: isoliert, geht an den Punkten durch das Brett. Alle anderen Drähte liegen unten.",
    "soldered lead": "Lötstelle",
    "wire from the top": "Draht von oben",
    "empty hole": "leeres Loch",
    "bars: bridges, coloured by net": "Balken: blanke Drähte",
}


def col(c):
    s = ""
    while c:
        c, r = divmod(c - 1, 26)
        s = chr(65 + r) + s
    return s


def h(loch):  # Aufdruck auf dem Brett, etwa M17, in der Schreibweise von edakit
    return f"{col(int(loch[1:]))}{ord(loch[0]) - 64}"


def plan():
    b = [
        "# Lötplan: Lochbrett 7 × 9 cm, ein Lötauge je Loch. Geschrieben von platine.py.",
        "# Quer gesehen: edakits Spalten A bis AD sind die Nummern 001 bis 030, seine Reihen 1 bis 24 die Buchstaben A bis X.",
        "[perfboard]",
        'kind = "pad-per-hole"',
        f"holes = [{NUMMERN}, {REIHEN}]",
        "",
        "[place]",
        f'J1 = {{ at = "{h(f"I{USB}")}", rot = 270 }}',
    ]

    def wire(netz, *loecher, seite="bottom"):
        draehte.extend(["[[wire]]", f'net = "{netz}"', f"path = {json.dumps([h(x) for x in loecher])}"])
        draehte.extend([f'side = "{seite}"', ""])

    draehte = []
    for i, n in enumerate(LED, 1):
        b.append(f'R{i if i < 9 else i + 2} = {{ at = "{h(f"{PLUS}{n}")}", rot = 90, span = 4 }}')
        b.append(f'D{i} = {{ anode = "{h(f"{LED_PLUS}{n}")}", cathode = "{h(f"{MINUS}{n}")}" }}')
        wire(f"LED{i}", f"{LED_PLUS}{n}", f"N{n}")
    b.append(f'R9 = {{ at = "{h("C22")}", rot = 270, span = 4 }}')
    b.append(f'R10 = {{ at = "{h("H24")}", rot = 270, span = 4 }}')
    wire("VLED", f"{PLUS}{LED[0]}", f"{PLUS}{LED[-1]}")
    wire("GND", f"{MINUS}{LED[0]}", f"{MINUS}{LED[-1]}")
    wire("GND", f"I{USB}", f"{MINUS}{USB}")
    # Dimmer: Transistor mit Beinen in C19 (Kollektor), D20 (Basis), C21 (Emitter), Poti mit den Enden in D15 und F15. Sein
    # Schleifer passt in E15, E14 oder E13, je nach Bauform
    b.append(f'Q1 = {{ at = "{h("C19")}", rot = 0 }}')
    b.append(f'RV1 = {{ at = "{h("D15")}", rot = 0 }}')
    b.append(f'R14 = {{ at = "{h("E16")}", rot = 0, span = 4 }}')
    b.append(f'R13 = {{ at = "{h("H15")}", rot = 270, span = 4 }}')
    wire("VBUS", f"B{USB}", "B14")
    wire("VBUS", "B19", "C19")
    wire("VBUS", "B15", "D15")
    wire("VLED", "C21", "E21")
    wire("VLED", "E21", f"{PLUS}21", seite="top")
    wire("BASIS", "D20", "E20")
    wire("DIM", "E13", "E16")
    wire("FUSS", "F15", "H15")
    wire("CC1", f"C{USB}", "C22")
    wire("GND", "G22", f"{MINUS}22")
    wire("CC2", f"H{USB}", "H24")
    (LICHT / "hardware/boards/main.toml").write_text("\n".join([*b, "", *draehte]) + "\n")


def bilder():
    for quelle, ziel in (("top", "oben"), ("bottom", "unten")):
        z = (LICHT / f"build/edakit/perfboard/main/{quelle}.svg").read_text()
        tausch = {col(n): str(n) for n in range(1, NUMMERN + 1)} | {str(r): col(r) for r in range(1, REIHEN + 1)}
        rand = re.compile(r'(<text [^>]*font-size="1\.05"[^>]*>)([A-Z]{1,2}|\d{1,2})(</text>)')
        z, anzahl = rand.subn(lambda m: m[1] + tausch[m[2]] + m[3], z)
        assert anzahl == 2 * (NUMMERN + REIHEN), f"{anzahl} Beschriftungen am Rand"
        for alt, neu in TEXTE.items():
            z = z.replace(f">{alt}<", f">{neu}<")
        englisch = re.findall(r">([^<]*\b(?:the|hole|wire|lead|side)s?\b[^<]*)<", z)
        assert not englisch, f"nicht übersetzt: {englisch}"
        (LICHT / f"loetplan-{ziel}.svg").write_text(z)
    (LICHT / "schaltplan.svg").write_text((LICHT / "build/edakit/schematic_main.svg").read_text())


bilder() if "--bilder" in sys.argv else plan()
