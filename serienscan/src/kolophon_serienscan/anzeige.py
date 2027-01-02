"""Was die Seite zeigt, als reine Daten."""
from collections.abc import Mapping, Sequence

from kolophon_core.serienscan import Art, Zuordnung, gleiches_werk, waehlbar_fuer_heft

from . import abgleich
from .bestand import Boxbuch

_AUSGABEFELDER = ("ausgabe", "titel", "autoren", "verlag", "auflage", "erscheinungsjahr", "isbn")


def buch(b: Boxbuch) -> dict:
    ort = b.buch.standort
    return {
        "exemplar": b.buch.exemplar, "titel": b.titel, "autor": b.autor, "bild": b.bild,
        "boden": ort.get("boden"), "reihe": ort.get("reihe"), "position": ort.get("position"),
        "gewaehlt": b.gewaehlt, "bestaetigt": b.buch.bestaetigt,
        "vorschlaege": [{n: v.get(n) for n in _AUSGABEFELDER} for v in b.vorschlaege],
    }


def kasten(k: abgleich.Kasten, buecher: Mapping[str, Boxbuch], zweifel: int, hefte: int) -> dict:
    return {
        "kasten": k[0], "raum": k[1],
        "buecher": sum(not b.neu for b in buecher.values()),
        "ohne_scan": sum(b.buch.gescannt is None for b in buecher.values()),
        "zweifel": zweifel, "hefte": hefte,
    }


def frage(eintrag: Mapping, z: Zuordnung, buecher: Mapping[str, Boxbuch],
          ohne: Sequence[Boxbuch], neu_moeglich: bool) -> dict:
    """Ein Zweifel mit den Büchern, die in Frage kommen, und allen übrigen ohne Scan."""
    titel, autor = abgleich.laut_katalog(eintrag)
    # Was seit dem Zweifel eindeutig wurde, bestätigt trotzdem ein Mensch
    passend = (z.exemplar,) if z.art == Art.EINDEUTIG else z.kandidaten
    return {
        "kennung": eintrag["kennung"], "isbn": eintrag["isbn"], "grund": eintrag["grund"],
        "titel": titel, "autor": autor, "neu": neu_moeglich,
        "kandidaten": [buch(buecher[x]) for x in passend],
        "weitere": [buch(b) for b in ohne if b.buch.exemplar not in passend and not b.neu],
    }


def auswahl(eintrag: Mapping, gescannt: set) -> dict:
    """Die Frage, welche von mehreren ISBN ein Buch hat, mit dem, was der Katalog je Nummer nennt, und
    ob in diesem Kasten schon eine davon gescannt ist."""
    return {
        "kennung": eintrag["kennung"], "isbn": None, "grund": eintrag["grund"], "titel": None,
        "wahl": [{"isbn": isbn, "gescannt": isbn in gescannt,
                  **{n: eintrag["ausgaben"].get(isbn, {}).get(n) for n in ("titel", "verlag", "jahr")}}
                 for isbn in eintrag["isbns"]],
    }


def wartend(eintrag: Mapping) -> dict:
    titel, autor = abgleich.laut_katalog(eintrag)
    return {"kennung": eintrag["kennung"], "isbn": eintrag["isbn"], "titel": titel, "autor": autor}


def nummer(art: str, wert: str) -> str:
    return f"ISSN {wert}" if art == "issn" else f"Reclam Nr. {wert}"


def heft(eintrag: Mapping, buecher: Mapping[str, Boxbuch]) -> dict:
    """Ein Heft ohne ISBN; mit Vorschlag die Bücher, denen es gehören kann, passende zuerst."""
    v = eintrag["vorschlag"]
    zur_wahl = [b for b in buecher.values() if v and not b.neu and waehlbar_fuer_heft(b.buch)]
    passend = [b for b in zur_wahl if gleiches_werk(b.buch, v)]
    return {
        "kennung": eintrag["kennung"], "nummer": nummer(eintrag["art"], eintrag["nummer"]),
        "name": eintrag["name"],
        "vorschlag": v and {
            "titel": v["titel"], "autor": "; ".join(v["autoren"]) or None, "reihe": v["reihe"]},
        "passend": [buch(b) for b in passend],
        "weitere": [buch(b) for b in zur_wahl if b not in passend],
    }
