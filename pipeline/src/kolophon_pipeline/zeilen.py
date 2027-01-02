"""Die Tabelle `sichtungen`: lesen, schreiben und was vor ihr schon zugeordnet war."""
import json

from kolophon_core.plaetze import Platz
from kolophon_core.sichtungen import FRAGE, Wie, Zeile

from . import ids
from .kontext import Kontext

_FELDER = ("raum", "kasten", "boden", "reihe", "position")


def platz_aus(standort: dict) -> Platz:
    return Platz(**{n: standort.get(n) for n in _FELDER})


def standort_aus(platz: Platz) -> dict:
    return {n: getattr(platz, n) for n in _FELDER}


def _platz(text: str | None) -> Platz | None:
    return None if text is None else platz_aus(json.loads(text))


def _text(platz: Platz | None) -> str | None:
    return None if platz is None else ids.kanonisch(standort_aus(platz))


def lesen(k: Kontext) -> dict[str, Zeile]:
    return {
        z["sichtung"]: Zeile(
            z["sichtung"], z["zeitpunkt"], z["entscheidung"], z["exemplar"], z["frage"],
            z["zugeordnet_um"], z["umstellung"], z["umgestelltes_exemplar"], _platz(z["von"]),
            _platz(z["nach"]), z["vergleich"], z["ruecken_vorher"], z["ruecken_nachher"],
            tuple(z["gleich_fuer_sperre"] or ()))
        for z in k.tabellen.lesen("sichtungen")
    }


def schreibbar(zeile: Zeile) -> dict:
    return {
        "sichtung": zeile.sichtung, "zeitpunkt": zeile.zeitpunkt, "exemplar": zeile.exemplar,
        "entscheidung": zeile.entscheidung, "frage": zeile.frage,
        "zugeordnet_um": zeile.zugeordnet_um, "umstellung": zeile.umstellung,
        "umgestelltes_exemplar": zeile.umgestelltes_exemplar, "von": _text(zeile.von),
        "nach": _text(zeile.nach), "vergleich": zeile.vergleich,
        "ruecken_vorher": zeile.ruecken_vorher, "ruecken_nachher": zeile.ruecken_nachher,
        "gleich_fuer_sperre": list(zeile.gleich_fuer_sperre),
    }


def ziel(zeile: Zeile) -> str | None:
    """Das Exemplar einer Zeile oder der Platzhalter ihrer offenen Frage."""
    if zeile.exemplar:
        return zeile.exemplar
    return FRAGE + zeile.frage if zeile.frage else None


def funde_bisher(
    k: Kontext, zeilen: dict[str, Zeile], aufnahme_je_fund: dict[str, str],
) -> tuple[dict[str, str], frozenset[str]]:
    """Je Fund, wem er gehört: nach `exemplare`, darüber die Tabelle `sichtungen`. Dazu die
    Funde, die nur `sichtungen` nennt.

    Eine Zeile zieht mit, was auf derselben Aufnahme beim selben Exemplar stand: die
    zusammengeführten Funde ihrer Bilder.
    """
    laut_exemplare = {f: e["exemplar"] for e in k.tabellen.lesen("exemplare") for f in e["buchruecken"]}
    je_aufnahme_und_exemplar: dict[tuple, list[str]] = {}
    for fund, exemplar in laut_exemplare.items():
        je_aufnahme_und_exemplar.setdefault((aufnahme_je_fund.get(fund), exemplar), []).append(fund)
    bisher = dict(laut_exemplare)
    mit_zeile = [(z, ziel(z)) for z in zeilen.values() if z.sichtung in aufnahme_je_fund]
    for z, wem in sorted(mit_zeile, key=lambda x: (x[0].zeitpunkt, x[0].sichtung)):
        if wem is None:
            continue
        vorher = laut_exemplare.get(z.sichtung)
        if vorher is not None:
            for fund in je_aufnahme_und_exemplar[aufnahme_je_fund[z.sichtung], vorher]:
                bisher[fund] = wem
        bisher[z.sichtung] = wem
    return bisher, frozenset(bisher) - frozenset(laut_exemplare)


def uebernommen(
    k: Kontext, zeilen: dict[str, Zeile], aufnahmen: list[dict], funde: dict[str, dict],
    ortsscans: dict[str, object],
) -> dict[str, Zeile]:
    """Zeilen für alles, was schon ein Exemplar hat und noch keine: ohne Suche als `platz`.

    `funde`: je Fund seine Zeile in `buchruecken`. `ortsscans`: je Scan ohne `exemplar` sein
    Ereignis.
    """
    exemplare = k.tabellen.lesen("exemplare")
    zeit = {a["aufnahme"]: a["abgeschlossen"] for a in aufnahmen}
    neu: dict[str, Zeile] = {}

    def uebernehmen(sichtung: str, wann, exemplar: str) -> None:
        neu[sichtung] = Zeile(sichtung, wann, str(Wie.PLATZ), exemplar)

    for e in exemplare:
        je_aufnahme: dict[str, list[dict]] = {}
        for fund in e["buchruecken"]:
            if fund in funde and funde[fund]["aufnahme"] in zeit:
                je_aufnahme.setdefault(funde[fund]["aufnahme"], []).append(funde[fund])
        for aufnahme, eigene in je_aufnahme.items():
            if not any(z["buchruecken"] in zeilen for z in eigene):
                erster = min(eigene, key=lambda z: (z["gefunden"], z["buchruecken"]))
                uebernehmen(erster["buchruecken"], zeit[aufnahme], e["exemplar"])

    bekannt = {e["exemplar"] for e in exemplare}
    for a in aufnahmen:
        kennung = ids.kennung("exemplar", "aufnahme", a["aufnahme"])
        if a["art"] == "buch" and not a["exemplar"] and a["aufnahme"] not in zeilen and kennung in bekannt:
            uebernehmen(a["aufnahme"], a["abgeschlossen"], kennung)

    getroffen = {z["ereignis"]: z["exemplar"] for z in k.tabellen.lesen("korrekturen")
                 if z["feld"] == "isbn_gescannt"}
    for ereignis, x in ortsscans.items():
        if ereignis in zeilen:
            continue
        angelegt = ids.kennung("exemplar", "ereignis", ereignis)
        if exemplar := getroffen.get(ereignis) or (angelegt if angelegt in bekannt else None):
            uebernehmen(ereignis, x.zeitpunkt, exemplar)
    return neu
