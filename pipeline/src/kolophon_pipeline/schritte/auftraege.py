"""Stand je Foto, auch der wartenden und abgelegten."""
from .. import bestand
from ..kontext import Kontext
from .dateien import abgelegte_aufnahmen, abschluesse


def lauf(k: Kontext) -> None:
    b = bestand.zusammensetzen(k)
    bisher = {z["bild"]: z for z in k.tabellen.lesen("auftraege")}
    fotos = {f["bild"]: f for f in k.tabellen.lesen("fotos")}
    zeilen: dict[str, dict] = {}

    def eintragen(bild, aufnahme, schritt, stand, versuche, fehler):
        werte = {"bild": bild, "aufnahme": aufnahme, "schritt": schritt, "stand": stand,
                 "versuche": versuche, "fehler": fehler}
        alt = bisher.get(bild)
        unveraendert = alt and all(alt[n] == w for n, w in werte.items())
        zeilen[bild] = werte | {"aktualisiert": alt["aktualisiert"] if unveraendert else k.uhr()}

    for a in b.aufnahmen:
        aufgabe = "seite_lesen" if a["art"] == "buch" else "buchruecken_finden"
        for bild in a["bilder"]:
            versuche = k.ki.versuche(aufgabe, fotos[bild]["sha256"])
            if bild in b.gescheitert:
                eintragen(bild, a["aufnahme"], aufgabe, "fehlgeschlagen", versuche, b.gescheitert[bild])
            elif b.fertig[bild]:
                eintragen(bild, a["aufnahme"], "fertig", "verarbeitet", versuche, None)
            else:
                alt = bisher.get(bild)
                grund = k.gruende.get(bild) or (alt and alt["fehler"])
                eintragen(bild, a["aufnahme"], aufgabe, "wartet", versuche, grund)
    bekannt = {a["aufnahme"] for a in b.aufnahmen}
    for datei in abschluesse(k):
        if datei["aufnahme"] not in bekannt:
            for bild in datei["bilder"]:
                eintragen(bild["bild"], datei["aufnahme"], "aufnahme", "wartet", 0, None)
    for aufnahme, bilder, _ in abgelegte_aufnahmen(k):
        if aufnahme not in bekannt:
            for bild in bilder:
                eintragen(bild, aufnahme, "aufnahme", "fehlgeschlagen", 0, "intern")
    k.tabellen.abgleichen("auftraege", zeilen.values(), loeschen=False)
