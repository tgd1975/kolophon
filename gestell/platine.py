# /// script
# requires-python = ">=3.11"
# ///
"""Lötplan der Leuchtleiste auf einem Lochbrett 7 × 9 cm, 24 × 30 Löcher, ein Lötauge je Loch.

    uv run --script gestell/platine.py               # schreibt licht/hardware/boards/main.toml
    uv run --script gestell/platine.py --schaltplan  # übernimmt den Schaltplan nach „edakit schematic draw“ in licht/

Gerechnet wird quer: Reihe A an der Wand, Nummer 1 links, Buchse rechts, von oben gesehen. Auf dem Brett stehen Buchstaben
für die Reihen und Nummern 001 bis 030 für die Spalten. edakit benennt umgekehrt, h() rechnet um. Die Bilder je Lötschritt
zeichnet loetbilder.py.
"""

import json, sys
from pathlib import Path

LICHT = Path(__file__).resolve().parent / "licht"
NUMMERN, REIHEN = 30, 24
PLUS, LED_PLUS, MINUS = "D", "I", "J"  # Reihen: Plusleitung, langes Bein der LEDs, Minusleitung mit dem kurzen Bein
LED = range(2, 30, 3)  # 10 LEDs, genau in der Mitte des Bretts
USB = 26  # Nummer, in der die Stiftleiste der USB-C-Platine steckt, Reihe M (VUSB) bis T (GND)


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
        f'J1 = {{ at = "{h(f"T{USB}")}", rot = 270 }}',
    ]

    def wire(netz, *loecher, seite="bottom"):
        draehte.extend(["[[wire]]", f'net = "{netz}"', f"path = {json.dumps([h(x) for x in loecher])}"])
        draehte.extend([f'side = "{seite}"', ""])

    draehte = []
    for i, n in enumerate(LED, 1):
        b.append(f'R{i if i < 9 else i + 2} = {{ at = "{h(f"{PLUS}{n}")}", rot = 270, span = 4 }}')
        b.append(f'D{i} = {{ anode = "{h(f"{LED_PLUS}{n}")}", cathode = "{h(f"{MINUS}{n}")}" }}')
        wire(f"LED{i}", f"{LED_PLUS}{n}", f"H{n}")
    wire("VLED", f"{PLUS}{LED[0]}", f"{PLUS}{LED[-1]}")
    wire("GND", f"{MINUS}{LED[0]}", f"{MINUS}{LED[-1]}")
    wire("GND", "T19", "T28")
    wire("GND", "T27", f"{MINUS}27")
    b.append(f'R9 = {{ at = "{h("N22")}", rot = 90, span = 4 }}')
    b.append(f'R10 = {{ at = "{h("S24")}", rot = 270, span = 4 }}')
    wire("CC1", f"N{USB}", "N22")
    wire("CC2", f"S{USB}", "S24")
    wire("GND", "T24", "W24")
    # Dimmer: Transistor mit Beinen in O19 (Kollektor), P20 (Basis), O21 (Emitter), Stiftleiste fürs Drehpoti in P15 bis R15
    b.append(f'Q1 = {{ at = "{h("O19")}", rot = 0 }}')
    b.append(f'RV1 = {{ at = "{h("P15")}", rot = 0 }}')
    b.append(f'R14 = {{ at = "{h("Q16")}", rot = 0, span = 4 }}')
    b.append(f'R13 = {{ at = "{h("T15")}", rot = 0, span = 4 }}')
    b.append(f'C1 = {{ at = "{h("S20")}", rot = 270 }}')
    wire("VBUS", f"M{USB}", "M14")
    wire("VBUS", "M15", "P15")
    wire("VBUS", "M19", "O19")
    wire("VLED", "O21", "N21")
    wire("VLED", "N21", f"{PLUS}21", seite="top")
    wire("BASIS", "P20", "S20")
    wire("DIM", "Q15", "Q16")
    wire("FUSS", "R15", "T15")
    (LICHT / "hardware/boards/main.toml").write_text("\n".join([*b, "", *draehte]) + "\n")


if __name__ == "__main__":  # zeichne.py liest die Spalten der LEDs, ohne etwas zu schreiben
    (LICHT / "schaltplan.svg").write_text((LICHT / "build/edakit/schematic_main.svg").read_text()) if "--schaltplan" in sys.argv else plan()
