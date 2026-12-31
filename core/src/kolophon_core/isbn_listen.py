"""ISBN-Listen in Blöcken. Jeder Posten läuft durch die Sperre."""
from collections.abc import Iterable
from dataclasses import dataclass

from .isbn import isbn13
from .sperre import Sperrangaben, verkaufsfreigabe
from .status import Status


@dataclass(frozen=True)
class Listenposten:
    exemplar: str
    isbn_gescannt: str | None  # vom Barcode; eine ISBN aus dem Katalog gehört nicht hierher
    weg: Status  # aus `verkauf.verkaufsweg`
    angaben: Sperrangaben
    ordnung: tuple = ()  # etwa (Kasten, Boden, Position), ohne None


@dataclass(frozen=True)
class Listeneintrag:
    exemplar: str
    isbn: str


def isbn_listen(
    posten: Iterable[Listenposten], blockgroesse: int
) -> tuple[tuple[Listeneintrag, ...], ...]:
    """Geordnet nach `ordnung` und Exemplar, unabhängig von der Reihenfolge der Eingabe.

    Ein Exemplar steht höchstens einmal da. Es fehlt ganz, wenn eine seiner Angaben sperrt
    oder es zwei verschiedene ISBN hat. Der Status von Hand geht dem Weg der Regeln vor.
    """
    if blockgroesse < 1:
        raise ValueError("blockgroesse muss mindestens 1 sein")
    ausgeschlossen, liste = set(), {}
    for p in sorted(posten, key=lambda p: (p.ordnung, p.exemplar, p.isbn_gescannt or "", p.weg)):
        if not verkaufsfreigabe(p.angaben).darf:
            ausgeschlossen.add(p.exemplar)
            continue
        isbn = isbn13(p.isbn_gescannt)
        verkaufen = p.angaben.status == Status.VERKAUFEN or p.weg == Status.VERKAUFEN
        if isbn and verkaufen:
            if liste.setdefault(p.exemplar, Listeneintrag(p.exemplar, isbn)).isbn != isbn:
                ausgeschlossen.add(p.exemplar)
    eintraege = [e for exemplar, e in liste.items() if exemplar not in ausgeschlossen]
    return tuple(
        tuple(eintraege[i : i + blockgroesse]) for i in range(0, len(eintraege), blockgroesse)
    )
