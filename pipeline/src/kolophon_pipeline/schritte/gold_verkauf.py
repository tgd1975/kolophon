"""Gold Verkauf: `besondere`, `verkauf`, `isbn_listen`, `pakete` und `kennzahlen`.

Entschieden wird in core/, gerechnet in `bewerten`; hier wird nur geschrieben, und zwar so, dass
zu keinem Zeitpunkt ein gesperrtes oder ungeprüftes Buch in einer Liste oder einem Paket steht,
auch nicht nach einem Abbruch:

1. Aus `isbn_listen` und `pakete` geht, was nicht mehr hineingehört.
2. In `verkauf` wird zuerst, wer neu gesperrt ist. Sonst stünde ein neuer Grund kurz in
   `besondere`, während `verkauf` das Buch noch frei nennt.
3. `besondere`, `verkauf`, danach `isbn_listen`, `pakete`, `kennzahlen` (contracts/).

`besondere` hält nur noch Gründe von Menschen. Was Regeln und KI früher geschrieben haben, geht
beim Abgleich; der Rest bleibt, auch bei Exemplaren, die der Lauf nicht kennt.

`verarbeitet` und `stand.json` schreiben die folgenden Schritte.
"""
from kolophon_core.isbn import isbn13
from kolophon_core.isbn_listen import Listenposten, isbn_listen
from kolophon_core.sperre import gesperrt, urteil_zum_grund
from kolophon_core.verkauf import ankaufsgruppe

from .. import bestand, kennzahlen
from ..auswerten import geltende_isbn
from ..bestand import Bestand
from ..bewerten import von_menschen
from ..exemplar import ORTSFELDER, Exemplar
from ..kontext import Kontext
from . import angaben


def _ort(e: Exemplar) -> dict:
    ort = angaben.standort(e.standort)
    return {n: ort[n] for n in ORTSFELDER}


def _buch(e: Exemplar) -> dict:
    return {"titel": angaben.text(e.wert("titel")), "autoren": angaben.texte(e.wert("autoren"))}


def _verkauf(b: Bestand, bilder: dict[str, list[str]], e: Exemplar) -> dict:
    bw = e.bewertung
    angenommen = e.menschlich("angenommen")
    return {
        "exemplar": e.kennung, **_buch(e), **_ort(e), "paket": e.paket,
        "ruecken_sha256": e.ruecken_sha256, "bilder": bilder.get(e.kennung, []),
        "status": str(bw.status), "weg": None if bw.weg is None else str(bw.weg),
        "hinweis": bw.hinweis, "begruendung": bw.begruendung,
        "isbn": isbn13(bw.isbn_gescannt or geltende_isbn(b, e)),
        "isbn_aus_scan": bw.isbn_gescannt is not None, "gruppe": ankaufsgruppe(e.buch),
        "zurueckgehalten": gesperrt(bw.angaben),
        "angenommen": angenommen if isinstance(angenommen, bool) else None,
    }


def _isbn_listen(k: Kontext, je: dict[str, Exemplar], verkauf: dict[str, dict]) -> list[dict]:
    posten = [
        Listenposten(n, e.bewertung.isbn_gescannt, e.bewertung.angaben,
                     tuple(verkauf[n][feld] for feld in ("kasten", "boden", "reihe", "position")))
        for n, e in je.items()
    ]
    spalten = ("titel", "raum", "kasten", "boden", "reihe", "position", "paket")
    return [
        {"liste": liste, "platz": platz, "weg": "verkaufen", "exemplar": x.exemplar, "isbn": x.isbn,
         **{n: verkauf[x.exemplar][n] for n in spalten}}
        for liste, block in enumerate(isbn_listen(posten, k.konfig.verkauf.blockgroesse), start=1)
        for platz, x in enumerate(block, start=1)
    ]


def _pakete(exemplare: list[Exemplar]) -> list[dict]:
    return [
        {"exemplar": e.kennung, "paket": e.stand["paket"].wert,
         "zugeordnet": e.stand["paket"].zeitpunkt, "ereignis": e.stand["paket"].kennung}
        for e in exemplare if e.paket is not None
    ]


def _besondere(b: Bestand, e: Exemplar) -> list[dict]:
    notizen = {x.kennung: x.daten.get("notiz") for x in b.ereignisse
               if x.art == "entscheidung_besonders"}
    zeilen = []
    for g in e.bewertung.gruende:
        urteil = urteil_zum_grund(g, e.bewertung.angaben)
        notiz = notizen.get(e.stand["entscheidung"].kennung) if urteil else None
        zeilen.append({
            "exemplar": e.kennung, "quelle": g.quelle, "ausloeser": g.ausloeser,
            "art_des_werts": str(g.art), "zeitpunkt": g.zeitpunkt, "grund": angaben.text(g.grund),
            "beleg": angaben.text(g.beleg), "sicherheit": g.sicherheit,
            "entscheidung": str(urteil.art) if urteil else None,
            "entschieden": urteil.zeitpunkt if urteil else None,
            "notiz": angaben.text(notiz, 2000),
            **_buch(e), **_ort(e), "ruecken_sha256": e.ruecken_sha256,
        })
    return zeilen


def _zu_unbekannten(k: Kontext, je: dict[str, Exemplar]) -> list[dict]:
    """Die Zeilen zu Exemplaren, die der Lauf nicht kennt: Was von Menschen stammt, verschwindet nie."""
    bleiben = {(n, g.quelle, g.ausloeser) for n, gruende in von_menschen(k).items() for g in gruende}
    return [z for z in k.tabellen.lesen("besondere")
            if z["exemplar"] not in je and (z["exemplar"], z["quelle"], z["ausloeser"]) in bleiben]


def _zuerst_sperren(k: Kontext, verkauf: dict[str, dict], listen: list[dict],
                    pakete: list[dict]) -> None:
    for tabelle, neu in (("isbn_listen", listen), ("pakete", pakete)):
        bleiben = {z["exemplar"] for z in neu}
        k.tabellen.abgleichen(
            tabelle, [z for z in k.tabellen.lesen(tabelle) if z["exemplar"] in bleiben])
    frei = {z["exemplar"] for z in k.tabellen.lesen("verkauf") if not z["zurueckgehalten"]}
    k.tabellen.abgleichen("verkauf", [
        z for n, z in verkauf.items() if n in frei and z["zurueckgehalten"]], loeschen=False)


def _beruecksichtigt(b: Bestand) -> set[str]:
    """Die Ereignisse, die in den Tabellen oben wirken: Alle ihre Exemplare sind bekannt."""
    offen = {x.kennung for x in b.offene}
    return {
        x.kennung for x in b.ereignisse
        if x.kennung not in b.abgelehnt
        and b.ziele.get(x.kennung, set()) <= b.exemplare.keys()
        and (x.kennung in b.ziele or x.kennung not in offen)
    }


def lauf(k: Kontext) -> set[str]:
    """Die Ereignisse und Nachfotos, die Gold berücksichtigt. Erst sie gelten als verarbeitet."""
    if k.zweck == "bibliothek":
        return set()
    b = bestand.holen(k)
    je = {n: b.exemplare[n] for n in sorted(b.exemplare)}
    bilder: dict[str, list[str]] = {}
    for bild, wer in sorted(b.bild_exemplare.items()):
        for n in wer:
            bilder.setdefault(n, []).append(bild)
    verkauf = {n: _verkauf(b, bilder, e) for n, e in je.items()}
    listen = _isbn_listen(k, je, verkauf)
    pakete = _pakete(list(je.values()))

    _zuerst_sperren(k, verkauf, listen, pakete)
    k.tabellen.abgleichen(
        "besondere", [z for e in je.values() for z in _besondere(b, e)] + _zu_unbekannten(k, je))
    k.tabellen.abgleichen("verkauf", verkauf.values())
    k.tabellen.abgleichen("isbn_listen", listen)
    k.tabellen.abgleichen("pakete", pakete)
    k.tabellen.abgleichen("kennzahlen", kennzahlen.rechnen(k.tabellen))
    return _beruecksichtigt(b) | b.nachfotos_verarbeitet
