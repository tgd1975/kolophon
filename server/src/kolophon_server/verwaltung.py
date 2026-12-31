"""Sammlungen und Geräteschlüssel anlegen und sperren. Bedient wird das über die Befehlszeile."""
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime

import kolophon_contracts as vertrag

from . import zeit
from .ablage import Ablage
from .anmeldung import hashwert
from .speicher import Sammlung, Schluessel, Speicher


class Verwaltungsfehler(Exception):
    pass


@dataclass(frozen=True)
class NeuerSchluessel:
    id: str
    klartext: str  # nur hier, gespeichert wird der Hash


def _pruefe(name: str, wert, was: str) -> None:
    if not vertrag.ist_gueltig(name, wert):
        raise Verwaltungsfehler(f"{was} ist ungültig: {vertrag.schema(name).get('description', '')}".rstrip(": "))


def lege_sammlung_an(speicher: Speicher, ablage: Ablage, kennung: str, name: str, zweck: str) -> None:
    """Wiederholbar; Name und Zweck einer Sammlung ändern sich damit nicht."""
    _pruefe("gemeinsam/SammlungKennung", kennung, "Die Kennung")
    _pruefe("gemeinsam/Text", name, "Der Name")
    _pruefe("gemeinsam/Zweck", zweck, "Der Zweck")
    sammlung = Sammlung(kennung, name, zweck)
    if not speicher.sammlung_anlegen(sammlung) and speicher.sammlung(kennung) != sammlung:
        raise Verwaltungsfehler("Diese Sammlung gibt es schon mit anderem Namen oder Zweck.")
    ablage.lege_an(kennung)


def erzeuge_schluessel(speicher: Speicher, sammlung: str, name: str, jetzt: datetime) -> NeuerSchluessel:
    if speicher.sammlung(sammlung) is None:
        raise Verwaltungsfehler("Diese Sammlung gibt es nicht.")
    _pruefe("gemeinsam/Text", name, "Der Name")
    neu = NeuerSchluessel(str(uuid.uuid4()), secrets.token_urlsafe(32))
    speicher.schluessel_anlegen(
        Schluessel(neu.id, sammlung, name, zeit.schreibe(jetzt)), hashwert(neu.klartext))
    return neu


def sperre_schluessel(speicher: Speicher, kennung: str) -> bool:
    """False: Diesen Schlüssel gibt es nicht."""
    return speicher.schluessel_sperren(kennung)
