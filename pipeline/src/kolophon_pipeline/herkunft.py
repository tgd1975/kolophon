"""Welche Exemplare die Aufnahmen ergeben: vom Regal und von einzeln aufgenommenen Büchern."""
from dataclasses import replace

from kolophon_core.ereignisse import AppEreignis, Rahmen, barcode_ereignis
from kolophon_core.ki_angaben import seiten_zusammen
from kolophon_core.zusammenfuehren import zusammenfuehren

from . import ids, regale
from .exemplar import Exemplar, ort
from .kontext import Kontext
from .scanzuordnung import ist_ortsscan
from .umstellung import ist_platzhalter
from .vorbereiten import lesung


def regal_exemplare(k: Kontext, b, fertige: list[dict]) -> None:
    zeilen = {z["buchruecken"]: z for z in k.tabellen.lesen("buchruecken")}
    aufnahmen = {a["aufnahme"]: a for a in fertige}
    # Was früher zum Exemplar gehörte und jetzt anderswo steht, geht nicht mehr dorthin zurück
    gesamt = b.bisher | b.regale.zuordnung
    funde: dict[str, set[str]] = {n: set() for n in b.regale.zuordnung.values() if not ist_platzhalter(n)}
    for fund, exemplar in gesamt.items():
        if exemplar in funde:
            funde[exemplar].add(fund)
    for bild, rahmen in b.regale.rahmen.items():
        b.bild_exemplare[bild] = {r.exemplar for r in rahmen}

    for kennung, eigene in sorted(funde.items()):
        alle = sorted((zeilen[f] for f in eigene if f in zeilen),
                      key=lambda z: (z["gefunden"], z["buchruecken"]))
        e = b.exemplare[kennung] = Exemplar(kennung, funde=[z["buchruecken"] for z in alle])
        e.aufnahme = alle[0]["aufnahme"]
        e.aufnahmen = sorted({z["aufnahme"] for z in alle if z["aufnahme"] in aufnahmen})
        e.zeit = max(aufnahmen[a]["abgeschlossen"] for a in e.aufnahmen)

        aktuell = [b.regale.aktuell[z["buchruecken"]] for z in alle if z["buchruecken"] in b.regale.aktuell]
        aktuell = aktuell or [regale.fund(z, k) for z in alle]
        # Derselbe Rücken auf mehreren Fotos: `core` entscheidet, was davon gilt
        e.ruecken = zusammenfuehren(
            [replace(f, links=0.0, rechts=1.0) for f in aktuell], k.konfig.schwellen)[0]
        r = e.ruecken
        e.gelesen = {"autor": r.autor, "titel": r.titel, "verlag": r.verlag, "sprache": r.sprache,
                     "schrift": r.schrift}
        bester = max(aktuell, key=lambda f: (not f.angeschnitten, f.titel is not None, f.sicherheit,
                                             f.rechts - f.links, f.kennung))
        e.ruecken_sha256 = lesung(k, zeilen[bester.kennung]["sha256"], None).sha
        e.breite_relativ = bester.rechts - bester.links
        e.hoehe_relativ = bester.unten - bester.oben

        for schluessel, boden in sorted(b.regale.boeden.items()):
            for aufnahme in e.aufnahmen:
                a = aufnahmen[aufnahme]
                if any(zeilen[f]["aufnahme"] == aufnahme for f in eigene & boden.funde):
                    e.orte.append((a["abgeschlossen"], aufnahme, ort(
                        boden.raum, boden.kasten, boden.boden, boden.reihe,
                        b.regale.positionen.get((schluessel, kennung)))))


def buch_exemplare(k: Kontext, b, fertige: list[dict], ereignisse: list[AppEreignis]) -> None:
    fotos = {f["bild"]: f for f in k.tabellen.lesen("fotos")}
    seiten: dict[str, list[dict]] = {}
    for s in k.tabellen.lesen("buchseiten"):
        seiten.setdefault(s["aufnahme"], []).append(s)
    bisher = {e["exemplar"] for e in k.tabellen.lesen("exemplare")}
    for aufnahme in fertige:
        nachscan = aufnahme["exemplar"]
        kennung = nachscan or b.umstellung.buecher.get(aufnahme["aufnahme"])
        if kennung is None:
            continue
        if ist_platzhalter(kennung):
            # Noch offen: kein Exemplar, aber eine Vormerkung zu diesen Bildern gilt ihm
            for seite in seiten.get(aufnahme["aufnahme"], ()):
                b.bild_exemplare.setdefault(seite["bild"], set()).add(kennung)
                b.regale.rahmen.setdefault(seite["bild"], []).append(Rahmen(kennung, 0.0, 0.0, 1.0, 1.0))
            continue
        if kennung not in b.exemplare:
            # Ein Nachscan legt kein zweites Exemplar an; ein unbekanntes Ziel wartet
            if nachscan and nachscan not in bisher:
                continue
            b.exemplare[kennung] = Exemplar(kennung, aufnahme=aufnahme["aufnahme"])
        e = b.exemplare[kennung]
        e.aufnahmen.append(aufnahme["aufnahme"])
        e.zeit = max(filter(None, (e.zeit, aufnahme["abgeschlossen"])))
        standort = dict(b.standorte[aufnahme["aufnahme"]])
        if nachscan:
            standort = _ergaenzt(standort, e, ereignisse, aufnahme["abgeschlossen"], b.umstellung.scans)
        e.orte.append((aufnahme["abgeschlossen"], aufnahme["aufnahme"], standort))
        antworten = []
        for seite in sorted(seiten.get(aufnahme["aufnahme"], ()), key=lambda s: s["bild"]):
            b.bild_exemplare.setdefault(seite["bild"], set()).add(kennung)
            b.regale.rahmen.setdefault(seite["bild"], []).append(Rahmen(kennung, 0.0, 0.0, 1.0, 1.0))
            if seite["seite"] == "ruecken":
                e.ruecken_sha256 = fotos[seite["bild"]]["sha256"]
            if barcode := barcode_ereignis(seite["bild"], aufnahme["geraet"],
                                           aufnahme["abgeschlossen"], seite["barcode"]):
                e.barcodes.append(barcode)
            antwort = k.ki.gespeichert("seite_lesen", seite["sha256"])
            if antwort is not None:
                antworten.append((seite["seite"], antwort.daten))
        gelesen, impressum = seiten_zusammen(antworten)
        e.impressum_isbn = impressum or e.impressum_isbn
        e.seiten.update(gelesen)


def _ergaenzt(genannt: dict, e: Exemplar, ereignisse: list[AppEreignis], bis, scans) -> dict:
    """Ein Nachscan nennt oft nur den Kasten: Im selben bleiben Boden, Reihe und Platz."""
    orte = [(zeit, ursache, wo) for zeit, ursache, wo in e.orte if zeit <= bis] + [
        (x.zeitpunkt, x.kennung, x.daten["standort"]) for x in ereignisse
        if x.zeitpunkt <= bis and (
            x.art == "standort_geaendert" and x.daten.get("exemplar") == e.kennung
            # Der Scan am Regal, der das Buch angelegt oder hierher gestellt hat
            or ist_ortsscan(x) and scans.get(x.kennung) == e.kennung)
    ]
    if not orte:
        return genannt
    davor = max(orte, key=lambda o: (o[0], o[1]))[2]
    if davor.get("kasten") != genannt["kasten"]:
        return genannt
    genannt["raum"] = genannt.get("raum") or davor.get("raum")
    if genannt.get("boden") in (None, davor.get("boden")):
        for feld in ("boden", "reihe", "position"):
            if genannt.get(feld) is None:
                genannt[feld] = davor.get(feld)
    return genannt
