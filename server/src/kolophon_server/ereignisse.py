"""Ereignisse annehmen: je Ereignis ein Ergebnis, abgelehnte werden nicht gespeichert."""
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cache, partial

import kolophon_contracts as vertrag

from . import eingabe, fachlogik, fehler, zeit
from .anmeldung import Zugang, geraet_passt
from .dienste import Dienste
from .speicher import Ereignis
from .tabellen import lesen

_MELDUNGEN = {
    "schema": "Das Ereignis passt nicht zum Vertrag.",
    "inhalt_abweichend": "Unter dieser Kennung gibt es schon ein anderes Ereignis.",
    "zweck_falsch": "Das passt nicht zum Zweck der Sammlung.",
    "vorgemerkt": "Dieses Buch ist vorgemerkt.",
    "isbn_ungueltig": "Die Prüfziffer der ISBN stimmt nicht.",
    "plan_widerspruechlich": "Der Regalplan widerspricht sich.",
    "sammlung_falsch": "Das Ereignis gehört zu einer anderen Sammlung.",
    "zeit_falsch": fehler.meldung("zeit_falsch"),
    "geraet_falsch": fehler.meldung("geraet_falsch"),
}
# Diese Arten können ein gesperrtes Buch in einen Verkauf bringen
_VERKAUFSARTEN = ("paket_zugeordnet", "ankauf_gemeldet", "status_geaendert")


@dataclass(frozen=True)
class _Lage:
    """Was die Tabellen der Pipeline zur Sperre sagen."""

    verarbeitet: set[str] = field(default_factory=set)
    gruende: dict[str, list[dict]] = field(default_factory=dict)  # je Exemplar
    bilder: dict[str, list[str]] = field(default_factory=dict)  # je Exemplar
    zurueckgehalten: set[str] = field(default_factory=set)  # Exemplare laut `verkauf`


def nimm_an(dienste: Dienste, wer: Zugang, stapel: list) -> list[dict]:
    # Erst beim ersten Ereignis, das sie braucht, und dann für den ganzen Stapel
    lage = cache(partial(_lies_lage, dienste, wer.sammlung.kennung))
    passt = cache(partial(geraet_passt, dienste.speicher, wer))  # je Gerät einmal
    ergebnisse = []
    try:
        with dienste.speicher.buendel():
            for stelle, ereignis in enumerate(stapel):
                ergebnisse.append(_ergebnis(
                    stelle, ereignis, *_eines(dienste, wer, ereignis, passt, lage)))
    finally:
        # Auch wenn der Stapel abbricht: Was angenommen ist, wird verarbeitet
        if any(e["ergebnis"] != "abgelehnt" for e in ergebnisse):
            dienste.pipeline.anstossen(wer.sammlung)
    return ergebnisse


def _ergebnis(stelle: int, ereignis, ergebnis: str, grund: str | None) -> dict:
    kennung = ereignis.get("kennung") if isinstance(ereignis, dict) else None
    if not isinstance(kennung, str) or not eingabe.UUID.fullmatch(kennung):
        kennung = None
    return {"stelle": stelle, "kennung": kennung, "ergebnis": ergebnis,
            "grund": grund, "meldung": _MELDUNGEN.get(grund)}


def _eines(dienste: Dienste, wer: Zugang, ereignis, passt: Callable[[str], bool],
           lage: Callable[[], _Lage]) -> tuple[str, str | None]:
    """Die Reihenfolge der Prüfungen: erst was nie geht, dann Wiederholung, dann die Lage."""
    sammlung = wer.sammlung.kennung
    zeitpunkt = _zeitpunkt(ereignis)
    if zeitpunkt is None:
        return "abgelehnt", "schema"
    if ereignis["sammlung"] != sammlung:
        return "abgelehnt", "sammlung_falsch"
    if not passt(ereignis["geraet"]):
        return "abgelehnt", "geraet_falsch"
    vorhanden = dienste.speicher.ereignis(sammlung, ereignis["kennung"])
    if vorhanden is None:
        grund = _ablehnung(dienste, wer, ereignis, zeitpunkt, lage)
        if grund:
            return "abgelehnt", grund
        neu = Ereignis(ereignis["kennung"], ereignis, zeit.schreibe(dienste.uhr()))
        gespeichert, angelegt = dienste.speicher.ereignis_anlegen(sammlung, neu)
        ergebnis = "angenommen" if angelegt else "bekannt"
    else:
        gespeichert, ergebnis = vorhanden, "bekannt"
    if gespeichert.inhalt != ereignis:
        return "abgelehnt", "inhalt_abweichend"
    # Auch beim bekannten: Ein Abbruch kann zwischen Speicher und Ablage liegen
    dienste.ablage.schreibe_ereignis(sammlung, gespeichert.kennung, {
        "empfangen": gespeichert.empfangen, "ereignis": gespeichert.inhalt})
    return ergebnis, None


def _zeitpunkt(ereignis):
    """None, wenn das Ereignis nicht zum Vertrag passt."""
    if not eingabe.zeichen_in_ordnung(ereignis) or not vertrag.ist_gueltig("ereignisse/ereignis", ereignis):
        return None
    try:
        return zeit.lies(ereignis["zeitpunkt"])
    except ValueError:
        return None


def _ablehnung(dienste: Dienste, wer: Zugang, ereignis: dict, zeitpunkt,
               lage: Callable[[], _Lage]) -> str | None:
    art, daten = ereignis["art"], ereignis["daten"]
    if zeit.in_der_zukunft(zeitpunkt, dienste.uhr()):
        return "zeit_falsch"
    if not _passt_zum_zweck(wer.sammlung.zweck, art, daten):
        return "zweck_falsch"
    isbn = _isbn(art, daten)
    if isbn is not None and not fachlogik.isbn_gueltig(isbn):
        return "isbn_ungueltig"
    if art == "regal_beschrieben" and not fachlogik.plan_stimmig(daten):
        return "plan_widerspruechlich"
    if wer.sammlung.zweck == "aufloesen" and art in _VERKAUFSARTEN:
        return _sperre(dienste, wer, ereignis, lage())
    return None


def _isbn(art: str, daten: dict) -> str | None:
    if art == "isbn_gescannt":
        return daten["isbn"]
    if art == "angabe_korrigiert" and daten["feld"] == "isbn":
        return daten["wert"]
    return None


def _passt_zum_zweck(zweck: str, art: str, daten: dict) -> bool:
    if art == "status_geaendert":
        return fachlogik.status_passt_zum_zweck(daten["status"], zweck)
    return zweck == "aufloesen" or art not in ("paket_zugeordnet", "ankauf_gemeldet")


def _lies_lage(dienste: Dienste, sammlung: str) -> _Lage:
    stand = dienste.ablage.stand_wenn_da(sammlung)
    if stand is None or stand["stand"] is None:
        return _Lage()
    # Lesereihenfolge laut Vertrag: verarbeitet zuerst, verkauf zuletzt
    verarbeitet = lesen.verarbeitet(dienste.tabellen, sammlung)
    gruende: dict[str, list[dict]] = {}
    for zeile in lesen.besondere(dienste.tabellen, sammlung):
        gruende.setdefault(zeile["exemplar"], []).append(zeile)
    verkauf = lesen.verkauf(dienste.tabellen, sammlung)
    return _Lage(
        verarbeitet, gruende, {z["exemplar"]: z["bilder"] for z in verkauf},
        {z["exemplar"] for z in verkauf if z["zurueckgehalten"]})


def _sperre(dienste: Dienste, wer: Zugang, ereignis: dict, lage: _Lage) -> str | None:
    """Trägt Gründe zusammen; ob sie sperren, entscheidet core/."""
    exemplar = ereignis["daten"]["exemplar"]
    # Je Ereignis neu: Eine Entscheidung im selben Stapel gilt sofort
    angenommene = [e.inhalt for e in dienste.speicher.ereignisse(
        wer.sammlung.kennung, ("vorgemerkt", "entscheidung_besonders"))]
    return fachlogik.ablehnungsgrund(
        ereignis, gruende=lage.gruende.get(exemplar, []), angenommene=angenommene,
        bilder=lage.bilder.get(exemplar, []), verarbeitet=lage.verarbeitet,
        zurueckgehalten=exemplar in lage.zurueckgehalten)
