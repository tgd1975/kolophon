"""ISBN-Listen in Blöcken. Jeder Posten läuft durch die Sperre."""
from collections.abc import Iterable
from dataclasses import dataclass

from .isbn import isbn13
from .sperre import Sperrangaben, verkaufsfreigabe
from .status import Status
from .verkaufsregeln import HOECHSTE_BLOCKGROESSE


@dataclass(frozen=True)
class Listenposten:
    exemplar: str
    isbn_gescannt: str | None  # vom Barcode; eine ISBN aus dem Katalog gehört nicht hierher
    angaben: Sperrangaben  # mit dem wirksamen Status, `status.wirksamer_status`
    ordnung: tuple = ()  # etwa (Kasten, Boden, Reihe, Position); None kommt zuerst


@dataclass(frozen=True)
class Listeneintrag:
    exemplar: str
    isbn: str


def isbn_listen(
    posten: Iterable[Listenposten], blockgroesse: int
) -> tuple[tuple[Listeneintrag, ...], ...]:
    """Geordnet nach `ordnung` und Exemplar, unabhängig von der Reihenfolge der Eingabe.

    Nur Exemplare mit Status „verkaufen“ und ohne Ankaufsergebnis, jedes höchstens einmal.
    Es fehlt ganz, wenn eine seiner Angaben sperrt oder es zwei verschiedene ISBN hat.
    """
    if not 1 <= blockgroesse <= HOECHSTE_BLOCKGROESSE:
        raise ValueError(f"blockgroesse muss zwischen 1 und {HOECHSTE_BLOCKGROESSE} liegen")
    ausgeschlossen, liste = set(), {}
    for p in sorted(posten, key=_rang):
        if p.angaben.ankauf_gemeldet or not verkaufsfreigabe(p.angaben).darf:
            ausgeschlossen.add(p.exemplar)
            continue
        isbn = isbn13(p.isbn_gescannt)
        if isbn and p.angaben.status == Status.VERKAUFEN:
            if liste.setdefault(p.exemplar, Listeneintrag(p.exemplar, isbn)).isbn != isbn:
                ausgeschlossen.add(p.exemplar)
    eintraege = [e for exemplar, e in liste.items() if exemplar not in ausgeschlossen]
    return tuple(
        tuple(eintraege[i : i + blockgroesse]) for i in range(0, len(eintraege), blockgroesse)
    )


def _rang(p: Listenposten) -> tuple:
    return tuple(map(_teil, p.ordnung)), p.exemplar, p.isbn_gescannt or ""


def _teil(teil) -> tuple:
    """Leeres zuerst, dann Zahlen, dann Texte: So lässt sich auch Gemischtes ordnen."""
    if teil is None:
        return (0, 0, "")
    if isinstance(teil, (int, float)):
        return (1, teil, "")
    return (2, 0, str(teil))
