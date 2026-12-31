"""Anmeldung mit Geräteschlüssel: ein Schlüssel gilt für genau eine Sammlung."""
import hashlib
from dataclasses import dataclass

from fastapi import Request

from .fehler import Fehler
from .speicher import Sammlung, Schluessel, Speicher

KOPF = "X-Kolophon-Geraet"
# Weitere Arten (etwa die der Databricks App) kommen dazu, eine Vorgabe gibt es nie
ANMELDUNGEN = ("geraeteschluessel",)


@dataclass(frozen=True)
class Zugang:
    sammlung: Sammlung
    schluessel: Schluessel


def hashwert(klartext: str) -> str:
    return hashlib.sha256(klartext.encode("utf-8", "surrogateescape")).hexdigest()


def zugang(request: Request) -> Zugang:
    speicher = request.app.state.dienste.speicher
    klartext = request.headers.get(KOPF)
    schluessel = speicher.schluessel_nach_hash(hashwert(klartext)) if klartext else None
    if schluessel is None or schluessel.gesperrt:
        raise Fehler("nicht_angemeldet")
    sammlung = speicher.sammlung(schluessel.sammlung)
    if sammlung is None:
        raise Fehler("nicht_angemeldet")
    return Zugang(sammlung, schluessel)


def geraet_passt(speicher: Speicher, wer: Zugang, geraet: str) -> bool:
    """Beim ersten Gebrauch wird der Schlüssel an das Gerät gebunden."""
    return speicher.geraet_binden(wer.schluessel.id, geraet) == geraet
