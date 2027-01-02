"""Was der Server weiß und was hier noch wartet, zusammengeführt. Ohne Netz und Dateien.

contracts/README.md, „Stand“: Eigene angenommene Eingaben gelten über dem Stand des Servers, bis
`info.stand` jünger ist als ihre Annahme. Ein neues Buch (Scan mit `standort`) darf auch dann noch
offen sein („Scan am Regal“): Vergessen ist es erst, wenn der Server ein Exemplar mehr mit dieser
ISBN nennt als beim Anlegen.
"""
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timedelta

from kolophon_core.scans import im_kasten
from kolophon_core.serienscan import Kastenbuch, regalfolge

from .bestand import Bestand, Boxbuch

Kasten = tuple[str, str | None]  # Kasten und Raum


def _ort(eintrag: Mapping) -> dict:
    return {"kasten": eintrag["kasten"], "raum": eintrag["raum"]}


def im_eintrag(eintrag: Mapping, kasten: Kasten) -> bool:
    return im_kasten(_ort(eintrag), {"kasten": kasten[0], "raum": kasten[1]})


def ist_neues_buch(eintrag: Mapping) -> bool:
    return bool(eintrag["ereignis"]) and "standort" in eintrag["ereignis"]["daten"]


def laut_katalog(eintrag: Mapping) -> tuple[str | None, str | None]:
    """Titel und Autor, soweit ein Katalog sie zur ISBN genannt hat."""
    angabe = next(iter(eintrag.get("angaben") or ()), {})
    return angabe.get("titel"), "; ".join(angabe.get("autoren") or ()) or None


def kaesten(bestand: Bestand, wartendes: Sequence[Mapping]) -> list[Kasten]:
    """Auch Kästen, die nur noch in Wartendem vorkommen. Ein fehlender Raum passt zu jedem:
    Steht für einen Kasten irgendwo ein Raum, gibt es ihn nicht zusätzlich ohne."""
    raeume: dict[str, set[str]] = {}
    for kasten, raum in [*bestand.orte(), *((e["kasten"], e["raum"]) for e in wartendes)]:
        raeume.setdefault(kasten, set())
        if raum:
            raeume[kasten].add(raum)
    return [(kasten, raum)
            for kasten in sorted(raeume, key=lambda k: regalfolge({"boden": k}, ""))
            for raum in sorted(raeume[kasten]) or [None]]


def _korrigiert(b: Boxbuch, feld: str, wert) -> Boxbuch:
    """Was von hier aus korrigiert wird (Hefte ohne ISBN). Das Buch gilt dann als von Hand bestimmt."""
    buch, sicht = {"bestaetigt": True}, {}
    if feld in ("titel", "autoren") and not b.buch.bestaetigt:
        # Die gewählte Ausgabe war die eines anderen Buchs (contracts/README.md, „Korrektur“)
        buch.update(isbn=None, ausgaben=frozenset())
    if feld == "titel":
        buch["titel"] = sicht["titel"] = wert
    elif feld == "autoren":
        buch["autoren"], sicht["autor"] = tuple(wert), "; ".join(wert) or None
    elif feld in ("reihe", "band"):
        buch[feld] = wert
    return replace(b, buch=replace(b.buch, **buch), **sicht)


def buecher(bestand: Bestand, eintraege: Sequence[Mapping], kasten: Kasten) -> dict[str, Boxbuch]:
    """Der Bestand des Servers, darüber das hier Gescannte und Gewählte."""
    ergebnis = {b.buch.exemplar: b for b in bestand.buecher(*kasten)}
    for e in sorted(eintraege, key=lambda e: e["angelegt"]):
        if not (ereignis := e["ereignis"]):
            continue
        art, daten = ereignis["art"], ereignis["daten"]
        if b := ergebnis.get(daten.get("exemplar")):
            if art == "isbn_gescannt":
                ergebnis[daten["exemplar"]] = replace(b, buch=replace(b.buch, gescannt=daten["isbn"]))
            elif art == "angabe_korrigiert":
                ergebnis[daten["exemplar"]] = _korrigiert(b, daten["feld"], daten["wert"])
            elif art == "ausgabe_bestaetigt":
                ergebnis[daten["exemplar"]] = replace(b, gewaehlt=daten["ausgabe"], buch=replace(
                    b.buch, isbn=bestand.isbn_der_ausgabe(daten["ausgabe"]), ausgaben=frozenset(),
                    bestaetigt=True))
        elif ist_neues_buch(e) and im_eintrag(e, kasten):
            titel, autor = laut_katalog(e)
            kennung = f"neu:{e['kennung']}"
            ergebnis[kennung] = Boxbuch(
                Kastenbuch(kennung, daten["standort"], gescannt=daten["isbn"]),
                titel=titel, autor=autor, neu=True)
    return ergebnis


def ohne_scan_je_kasten(bestand: Bestand, eintraege: Sequence[Mapping]) -> Counter:
    """Erfasste Bücher ohne Scan, auch ohne den noch wartenden."""
    gescannt = {e["ereignis"]["daten"].get("exemplar") for e in eintraege
                if e["ereignis"] and e["ereignis"]["art"] == "isbn_gescannt"}
    return Counter(b.buch.standort["kasten"] for b in bestand.alle()
                   if b.buch.gescannt is None and b.buch.exemplar not in gescannt)


def je_fach(bestand: Bestand, eintraege: Sequence[Mapping]) -> Counter:
    """Bücher je Kasten und Fach: die des Servers und die neu gescannten, die er noch nicht kennt."""
    je = Counter((ort["kasten"], ort.get("boden")) for ort in bestand.im_regal())
    je.update((ort["kasten"], ort.get("boden")) for e in eintraege if ist_neues_buch(e)
              for ort in (e["ereignis"]["daten"]["standort"],))
    return je


def erwartet(bestand: Bestand, eintraege: Sequence[Mapping], isbn: str, standort: Mapping) -> int:
    """So viele Exemplare dort tragen diesen Scan, sobald alles Wartende angekommen ist."""
    da, neue = bestand.gescannte(isbn, standort), 0
    for e in eintraege:
        if not (ereignis := e["ereignis"]) or ereignis["art"] != "isbn_gescannt":
            continue
        daten = ereignis["daten"]
        if daten["isbn"] != isbn:
            continue
        if "standort" in daten:
            neue += im_kasten(daten["standort"], standort)
        elif im_kasten(bestand.exemplare.get(daten["exemplar"], {}).get("standort", _ort(e)), standort):
            da.add(daten["exemplar"])
    return len(da) + neue


def _juenger(stand: str | None, annahme: str | None) -> bool:
    """Der Kopf `Date` kennt nur ganze Sekunden: Erst ab der folgenden ist sicher, dass der Lauf
    nach der Annahme begann."""
    return bool(stand and annahme) and (
        datetime.fromisoformat(stand) >= datetime.fromisoformat(annahme) + timedelta(seconds=1))


def angekommen(bestand: Bestand, stand: str | None, eintrag: Mapping) -> bool:
    """Angenommenes, das der Stand des Servers jetzt selbst zeigt."""
    if not _juenger(stand, eintrag.get("angenommen")):
        return False
    if not ist_neues_buch(eintrag):
        return True
    daten = eintrag["ereignis"]["daten"]
    return len(bestand.gescannte(daten["isbn"], daten["standort"])) > eintrag["vorher"]


def wartet_am_server(stand: str | None, eintrag: Mapping) -> bool:
    """Ein neues Buch, das ein Lauf seit der Annahme offen gelassen hat."""
    return ist_neues_buch(eintrag) and _juenger(stand, eintrag.get("angenommen"))
