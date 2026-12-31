"""Kleine Bilder zu allen Fotos und Ausschnitten. Der Name folgt aus dem Inhalt."""
from .. import bilder
from ..kontext import Kontext
from ..vorbereiten import bilddatei


def lauf(k: Kontext) -> None:
    quellen = {f["sha256"]: f["datei"] for f in k.tabellen.lesen("fotos")}
    for z in k.tabellen.lesen("buchruecken"):
        quellen.setdefault(z["sha256"], bilddatei(z["sha256"]))
    for e in k.tabellen.lesen("exemplare"):
        if e["ruecken_sha256"]:
            quellen.setdefault(e["ruecken_sha256"], bilddatei(e["ruecken_sha256"]))
    groessen = {"klein": k.konfig.pipeline["thumbnail_klein"], "gross": k.konfig.pipeline["thumbnail_gross"]}
    for sha, datei in sorted(quellen.items()):
        fehlend = [g for g in groessen if not k.ablage.vorhanden(k.sammlung, f"bilder/{g}/{sha}.jpg")]
        roh = k.lies(datei) if fehlend else None
        if roh is None:
            continue
        try:
            bild = bilder.oeffnen(roh, k.konfig.grenzen.bild_pixel)
        except bilder.BildUnlesbar:
            continue
        for g in fehlend:
            k.ablage.speichern(k.sammlung, f"bilder/{g}/{sha}.jpg",
                               bilder.jpeg(bilder.verkleinert(bild, groessen[g])))
