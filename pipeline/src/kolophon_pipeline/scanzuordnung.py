"""Scans am Regal nennen den Standort: Welches Buch gemeint ist, steht in `sichtungen`."""
from dataclasses import replace

from kolophon_core.ereignisse import AppEreignis
from kolophon_core.sichtungen import Wie

from . import ids
from .auswerten import ausgabe_bestimmen
from .exemplar import ORTSFELDER, Exemplar, ort
from .kontext import Kontext
from .schritte.dateien import abschluesse


def ist_standortscan(x: AppEreignis) -> bool:
    """Eine Sichtung: ein ISBN-Scan mit Standort, mit oder ohne `exemplar`."""
    return (x.art == "isbn_gescannt" and isinstance(x.daten.get("isbn"), str)
            and isinstance(x.daten.get("standort"), dict)
            and isinstance(x.daten["standort"].get("kasten"), str)
            and ("exemplar" not in x.daten or isinstance(x.daten["exemplar"], str)))


def ist_ortsscan(x: AppEreignis) -> bool:
    """Ein Scan, der nur den Standort nennt."""
    return ist_standortscan(x) and "exemplar" not in x.daten


def neue_kennung(ereignis: str) -> str:
    """Die Kennung des Exemplars, das ein Scan am Regal anlegt."""
    return ids.kennung("exemplar", "ereignis", ereignis)


def wartende_aufnahmen(k: Kontext, b) -> list[tuple[str | None, dict]]:
    """Je hochgeladener, noch nicht verarbeiteter Aufnahme ihr Exemplar (bei Nachfotos) und Standort."""
    bekannt = {a["aufnahme"] for a in b.aufnahmen}
    return [
        (a["exemplar"], b.standorte[a["aufnahme"]]) for a in b.aufnahmen
        if not all(b.fertig[bild] for bild in a["bilder"])
    ] + [(d.get("exemplar"), d["standort"]) for d in abschluesse(k) if d["aufnahme"] not in bekannt]


def _ergaenzt(genannt: dict, e: Exemplar, bis) -> dict:
    """Ein Scan nennt oft nur den Kasten: Im selben bleiben Boden, Reihe und Platz."""
    standort = ort(*(genannt.get(n) for n in ORTSFELDER))
    davor = max((o for o in e.orte if o[0] <= bis), key=lambda o: (o[0], o[1]), default=None)
    if davor is None or davor[2].get("kasten") != standort["kasten"]:
        return standort
    standort["raum"] = standort["raum"] or davor[2].get("raum")
    if standort["boden"] in (None, davor[2].get("boden")):
        for feld in ("boden", "reihe", "position"):
            if standort[feld] is None:
                standort[feld] = davor[2].get(feld)
    return standort


def abgetrennte_umbenannt(b, ereignisse: list[AppEreignis]) -> list[AppEreignis]:
    """Ein Scan, der ein Buch nennt und beim Trennen an die neue Hälfte ging, gilt dieser."""
    def eines(x: AppEreignis) -> AppEreignis:
        ziel = b.umstellung.scans.get(x.kennung)
        if ist_standortscan(x) and x.daten.get("exemplar") and ziel and ziel != x.daten["exemplar"]:
            return replace(x, daten=x.daten | {"exemplar": ziel})
        return x

    return [eines(x) for x in ereignisse]


def zuordnen(k: Kontext, b, ereignisse: list[AppEreignis], hole, waehle) -> list[AppEreignis]:
    """Die Ereignisse, die zugeordneten Scans mit ihrem Exemplar; offene bleiben, wie sie sind."""
    ergebnis = []
    for x in sorted(ereignisse, key=lambda x: (x.zeitpunkt, x.kennung)):
        zeile = b.umstellung.zeilen.get(x.kennung) if ist_standortscan(x) else None
        ziel = b.umstellung.scans.get(x.kennung) if zeile else None
        e = b.exemplare.get(ziel)
        # Beim Trennen bekommt der Scan ein neues Exemplar, auch wenn er zuerst ein anderes meinte
        abgetrennt = zeile is not None and zeile.umgestelltes_exemplar not in (None, ziel)
        angelegt = ziel == neue_kennung(x.kennung) or abgetrennt
        if ziel and angelegt and e is None:
            e = b.exemplare[ziel] = Exemplar(ziel)
        if e is None:
            ergebnis.append(x)  # Noch offen, oder das Buch von damals fehlt gerade
            continue
        isbn, standort = x.daten["isbn"], x.daten["standort"]
        # Was nur am Platz gefunden wurde, ändert den Standort nicht
        bleibt = zeile.entscheidung == Wie.PLATZ and not angelegt or (
            zeile.entscheidung == Wie.GENANNT and not zeile.umstellung
            and e.orte and max(e.orte, key=lambda o: (o[0], o[1]))[2].get("kasten") != standort["kasten"])
        if not bleibt:
            e.zeit = max(filter(None, (e.zeit, x.zeitpunkt)))
            e.orte.append((x.zeitpunkt, x.kennung, _ergaenzt(standort, e, x.zeitpunkt)))
        ergebnis.append(replace(x, daten={"exemplar": ziel, "isbn": isbn}))
        if "exemplar" in x.daten and not abgetrennt:
            continue  # Die Ausgabe ist mit dem Barcode des Ereignisses schon bestimmt
        b.ortsscans[x.kennung] = ziel
        if any(c.zeitpunkt >= x.zeitpunkt for c in e.barcodes):
            continue  # Ein späterer Barcode vom Buch selbst gilt, die Ausgabe steht schon
        ausgabe_bestimmen(k, e, isbn, hole, waehle)
        for z in e.wahl.kandidaten:
            b.ausgaben[z["ausgabe"]] = z
    return ergebnis
