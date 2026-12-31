"""Noch nicht verarbeitet (contracts/): was der Server aus Listen, Paketen und Vorschlägen
weglässt, solange die Pipeline ein angenommenes Ereignis oder ein abgeschlossenes Nachfoto nicht
berücksichtigt hat.

Die Regel steht nur hier. Was beim Annehmen abgelehnt wird, entscheidet dagegen core/.
"""
from dataclasses import dataclass

from ..dienste import Dienste
from ..tabellen import lesen

_ARTEN = ("vorgemerkt", "entscheidung_besonders", "status_geaendert", "ankauf_gemeldet",
          "angabe_korrigiert")


@dataclass(frozen=True)
class Ausstehend:
    exemplare: frozenset[str]
    bilder: frozenset[str]
    isbn_offen: frozenset[str]  # nur für die ISBN-Listen

    def betrifft(self, zeile: dict) -> bool:
        """`zeile` aus verkauf."""
        return zeile["exemplar"] in self.exemplare or not self.bilder.isdisjoint(zeile["bilder"])


def haelt_zurueck(ereignis: dict) -> bool:
    art, daten = ereignis["art"], ereignis["daten"]
    if art == "entscheidung_besonders":
        return daten["entscheidung"] != "doch_verkaufen"
    if art == "status_geaendert":
        return daten["status"] != "verkaufen"
    return art in ("vorgemerkt", "ankauf_gemeldet")


def lies(dienste: Dienste, sammlung: str) -> Ausstehend:
    """Vor den Gold-Tabellen aufrufen: Sie berücksichtigen, was in `verarbeitet` steht."""
    ereignisse = [e.inhalt for e in dienste.speicher.ereignisse(sammlung, _ARTEN)]
    nachfotos = dienste.speicher.nachfotos(sammlung)
    verarbeitet = lesen.verarbeitet(dienste.tabellen, sammlung)
    neu = [e for e in ereignisse if e["kennung"] not in verarbeitet]
    offen = [e["daten"] for e in neu if haelt_zurueck(e)]
    return Ausstehend(
        frozenset(d["exemplar"] for d in offen if "exemplar" in d)
        # Auf den neuen Fotos kann stehen, was das Buch besonders macht
        | {exemplar for aufnahme, exemplar in nachfotos if aufnahme not in verarbeitet},
        frozenset(d["bild"] for d in offen if "bild" in d),
        frozenset(e["daten"]["exemplar"] for e in neu
                  if e["art"] == "angabe_korrigiert" and e["daten"]["feld"] == "isbn"))
