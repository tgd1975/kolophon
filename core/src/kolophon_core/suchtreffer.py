"""Wie viele Treffer einer lockeren Katalogsuche dasselbe Buch sind wie das gewählte.

Die Zahl sagt, wie verbreitet ein Buch ist („selten“). Lieber zu wenig als zu viel: Eine kleine
Zahl schützt das Buch.
"""
from collections.abc import Mapping, Sequence

from .bandvergleich import anderer_band, gleicher_band
from .vergleich import vergleichsform


def _titel(ausgabe: Mapping) -> str:
    return vergleichsform(" ".join([ausgabe.get("titel") or "", *ausgabe.get("teiltitel", ())]))


def _untertitel(ausgabe: Mapping) -> str:
    return vergleichsform(" ".join(ausgabe.get("untertitel", ())))


def _autoren(ausgabe: Mapping) -> frozenset[frozenset[str]]:
    """Je Autor seine Wörter: „Nachname, Vorname“ und „Vorname Nachname“ sind gleich."""
    namen = (frozenset(vergleichsform(a).split()) for a in ausgabe.get("autoren") or ())
    return frozenset(filter(None, namen))


def gleiche_ausgaben(gelesen: str | None, ausgaben: Sequence[Mapping], gewaehlt: int) -> int:
    """Die gewählte Ausgabe und alle, die nach Titel samt Teiltitel, Untertitel, Autoren und Band
    dasselbe Buch sind. Nennt eine andere keinen Autor, widerspricht das nicht; ein Untertitel muss
    auf beiden Seiten stehen oder auf keiner. `gelesen`: der gelesene Titel."""
    eine = ausgaben[gewaehlt]
    titel, untertitel, autoren = _titel(eine), _untertitel(eine), _autoren(eine)

    def gleich(andere: Mapping) -> bool:
        namen = _autoren(andere)
        return (bool(titel) and _titel(andere) == titel and _untertitel(andere) == untertitel
                and (not namen or namen == autoren)
                and gleicher_band(eine, andere, gelesen) and not anderer_band(gelesen, andere))

    return 1 + sum(gleich(a) for platz, a in enumerate(ausgaben) if platz != gewaehlt)
