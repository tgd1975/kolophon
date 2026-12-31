"""Vollständige Aufnahmen nach Bronze: alle Bilder da, Prüfsummen stimmen."""
from .. import bilder, ids, zeit
from ..kontext import Kontext
from .dateien import abschluesse, protokoll


def lauf(k: Kontext) -> None:
    bekannt = {a["aufnahme"] for a in k.tabellen.lesen("aufnahmen")}
    aufnahmen, fotos, seiten = [], [], []
    for datei in list(abschluesse(k)):
        aufnahme = datei["aufnahme"]
        if aufnahme in bekannt:
            continue
        inhalte = [k.lies(b["datei"]) for b in datei["bilder"]]
        if any(i is None for i in inhalte):
            continue  # wartet, bis alles da ist
        if any(ids.sha256(i) != b["sha256"] for i, b in zip(inhalte, datei["bilder"])):
            protokoll.warning("Aufnahme %s: Prüfsumme falsch, wird abgelegt", aufnahme)
            k.ablage.ablegen(k.sammlung, "eingang", f"{aufnahme}.json")
            abschluesse(k).remove(datei)  # Für die folgenden Schritte ist sie abgelegt
            continue
        standort = datei["standort"]
        for platz, (bild, inhalt) in enumerate(zip(datei["bilder"], inhalte), start=1):
            try:
                breite, hoehe = bilder.oeffnen(inhalt, k.konfig.grenzen.bild_pixel).size
            except bilder.BildUnlesbar:
                breite = hoehe = None
            bewegung = bild.get("bewegung") or {}
            fotos.append({
                "bild": bild["bild"], "aufnahme": aufnahme, "reihenfolge": platz,
                "sha256": bild["sha256"], "datei": bild["datei"], "kasten": standort["kasten"],
                "boden": standort.get("boden"), "aufgenommen": zeit.lesen(bild["aufgenommen"]),
                "breite": breite, "hoehe": hoehe,
                "bewegung_x": bewegung.get("x"), "bewegung_y": bewegung.get("y"),
                "naechster_boden": bool(bild.get("naechster_boden")),
            })
            if datei["art"] == "buch":
                seiten.append({
                    "bild": bild["bild"], "aufnahme": aufnahme, "sha256": bild["sha256"],
                    "barcode": bild.get("barcode"),
                    # Ohne Angabe: Mit Barcode ist es die Rückseite, sonst die Vorderseite
                    "seite": bild.get("seite") or ("rueckseite" if bild.get("barcode") else "vorderseite"),
                })
        aufnahmen.append({
            "aufnahme": aufnahme, "art": datei["art"], "geraet": datei["geraet"],
            "exemplar": datei.get("exemplar"), "raum": standort.get("raum"),
            "kasten": standort["kasten"], "boden": standort.get("boden"),
            "reihe": standort.get("reihe"), "position": standort.get("position"),
            "begonnen": zeit.lesen(datei["begonnen"]),
            "abgeschlossen": zeit.lesen(datei["abgeschlossen"]),
            "anzahl": datei["anzahl"], "bilder": [b["bild"] for b in datei["bilder"]],
        })
    # Die Aufnahme zuletzt: Erst sie gilt, ein Abbruch davor wird nachgeholt
    k.tabellen.anhaengen("fotos", fotos)
    k.tabellen.anhaengen("buchseiten", seiten)
    k.tabellen.anhaengen("aufnahmen", aufnahmen)
