"""Was die Seite zeigt, als reine Daten."""
from collections.abc import Mapping, Sequence

from kolophon_core.regalplan import OBENAUF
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


def andere_fragen(kasten: str, raum: str | None, regale: Sequence[Mapping], zahl: int) -> dict:
    """Offene Fragen eines anderen Kastens, für den Weg dorthin."""
    o = ort(kasten, None, regale)
    name = f"Kasten {o['buchstabe']} · {o['name']}" if o["buchstabe"] else \
        f"Kasten {kasten}" + (f" ({raum})" if raum else "")
    return {"kasten": kasten, "raum": raum, "name": name, "zahl": zahl}


def regal(r: Mapping, je_fach: Mapping[tuple, int], offen: Mapping[str, Mapping]) -> dict:
    """Ein Regal des Plans, je Fach mit der Zahl seiner Bücher und je Kasten mit dem, was offen ist.

    `offen`: je Art („zweifel“, „hefte“, „ohne_scan“) die Zahl je Kasten."""
    return {
        **{n: r[n] for n in ("regal", "wohnung", "zimmer", "name")},
        "kaesten": [{
            **{n: k[n] for n in ("kasten", "buchstabe", "spalte", "ebene", "aufsatz")},
            **{art: zahl.get(k["kasten"], 0) for art, zahl in offen.items()},
            "faecher": [{"boden": f["boden"], "buecher": je_fach.get((k["kasten"], f["boden"]), 0)}
                        for f in k["faecher"]],
        } for k in r["kaesten"]],
    }


def bekannter_kasten(code: str, regale: Sequence[Mapping], faecher: Sequence[str],
                     belegung: Mapping[tuple, Sequence[int]]) -> dict:
    """Ein Kasten, den es schon gibt, zum Wiederverwenden in einem Regal; je Boden, was darin steht."""
    belegt = [[boden, *zahlen] for (kasten, boden), zahlen in belegung.items() if kasten == code]
    kasten = {"kasten": code, "regal": None, "regal_id": None, "aufsatz": False, "faecher": list(faecher),
              "buecher": sum(buecher for _, buecher, _ in belegt), "belegt": belegt}
    for r in regale:
        for k in r["kaesten"]:
            if k["kasten"] == code:
                return {**kasten, "regal": r["name"], "regal_id": r["regal"], "aufsatz": k["aufsatz"]}
    return kasten


def orte(regale: Sequence[Mapping], standorte: Sequence[tuple[str, str | None]]) -> dict:
    """Bekannte Wohnungen und Zimmer als Vorschläge; Räume an Büchern gehören zu keiner Wohnung."""
    zimmer = dict.fromkeys((r["wohnung"], r["zimmer"]) for r in regale)
    belegt = {z for _, z in zimmer}
    zimmer |= dict.fromkeys((None, raum) for _, raum in standorte if raum and raum not in belegt)
    return {"wohnungen": sorted({r["wohnung"] for r in regale}),
            "zimmer": [list(paar) for paar in zimmer]}


def ort(code: str, boden: str | None, regale: Sequence[Mapping]) -> dict:
    """Wo gerade gescannt wird, mit dem ganzen Weg, soweit der Plan ihn kennt."""
    for r in regale:
        for k in r["kaesten"]:
            if k["kasten"] == code:
                return {"kasten": code, "boden": boden, "buchstabe": k["buchstabe"], "regal": r["regal"],
                        "name": r["name"], "zimmer": r["zimmer"], "wohnung": r["wohnung"]}
    return {"kasten": code, "boden": boden, "buchstabe": None, "regal": None, "name": None,
            "zimmer": None, "wohnung": None}


def _fach(boden: str) -> str:
    """Wie die Seite die Fächer des Plans nennt."""
    if boden == OBENAUF:
        return "obenauf"
    return f"Fach {boden[1:]}" if boden.startswith("B") and boden[1:].isdigit() else boden


def wo_steht(kasten: str, raum: str | None, boden: str | None, regale: Sequence[Mapping]) -> str:
    """„Kasten A, Fach 1 (Wandregal)“; ein Kasten ohne Regal mit seiner Kennung."""
    o = ort(kasten, boden, regale)
    name = f"Kasten {o['buchstabe']}" if o["buchstabe"] else \
        f"Kasten {kasten}" + (f" ({raum})" if raum and not regale else "")
    if boden:
        name += f", {_fach(boden) if regale else f'Boden {boden}'}"
    return f"{name} ({o['name']})" if o["buchstabe"] else name


def frage(eintrag: Mapping, z: Zuordnung, buecher: Mapping[str, Boxbuch],
          ohne: Sequence[Boxbuch], neu_moeglich: bool) -> dict:
    """Ein Zweifel mit den Büchern, die in Frage kommen, und allen übrigen ohne Scan."""
    titel, autor = abgleich.laut_katalog(eintrag)
    # Was seit dem Zweifel eindeutig wurde, bestätigt trotzdem ein Mensch
    passend = (z.exemplar,) if z.art == Art.EINDEUTIG else z.kandidaten
    return {
        "kennung": eintrag["kennung"], "isbn": eintrag["isbn"], "grund": eintrag["grund"],
        "titel": titel, "autor": autor, "neu": neu_moeglich, "anderswo": None,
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
