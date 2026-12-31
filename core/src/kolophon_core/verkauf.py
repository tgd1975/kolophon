"""Verkaufsweg je Buch mit Begründung. Ob verkauft werden darf, entscheidet `sperre`."""
from dataclasses import dataclass

from .buch import Buch
from .isbn import isbn13
from .schwellen import Schwellen
from .status import Status
from .vergleich import sprachkuerzel
from .verkaufsregeln import Verkaufsregeln


@dataclass(frozen=True)
class Verkaufsweg:
    weg: Status  # OFFEN: keine Regel passt
    hinweis: str
    begruendung: str
    regel: str | None


def ankaufsgruppe(buch: Buch) -> str:
    """Je Gruppe wertet die Kennzahl aus, was der Ankauf genommen hat."""
    return buch.gattung or "unbekannt"


def isbn_wahrscheinlich(buch: Buch, schwellen: Schwellen) -> bool | None:
    """None: weder ISBN noch Jahr bekannt."""
    if isbn13(buch.isbn):
        return True
    if buch.ohne_isbn:
        return False
    if buch.jahr is None:
        return None
    return buch.jahr >= schwellen.isbn_wahrscheinlich_ab_jahr


def verkaufsweg(buch: Buch, regeln: Verkaufsregeln, schwellen: Schwellen) -> Verkaufsweg:
    """Die erste passende Regel gewinnt."""
    for regel in regeln.regeln:
        for bedingungen in regel.wenn:
            tatsachen = [_erfuellt(n, w, buch, regeln, schwellen) for n, w in bedingungen]
            if None not in tatsachen:
                begruendung = f"{regel.begruendung} ({', '.join(tatsachen)})"
                return Verkaufsweg(regel.weg, regel.hinweis, begruendung, regel.name)
    return Verkaufsweg(
        Status.OFFEN, "von Hand entscheiden",
        "Keine Regel passt, die Angaben zum Buch reichen nicht", None,
    )


def _erfuellt(
    name: str, wert, buch: Buch, regeln: Verkaufsregeln, schwellen: Schwellen
) -> str | None:
    """Die Tatsache, die die Bedingung erfüllt, oder None. Unbekanntes erfüllt nichts."""
    if name == "isbn":
        if isbn_wahrscheinlich(buch, schwellen) is not wert:
            return None
        if isbn := isbn13(buch.isbn):
            return f"ISBN {isbn}"
        if buch.ohne_isbn:
            return "ohne ISBN"
        return f"erschienen {buch.jahr}, ISBN {'wahrscheinlich' if wert else 'unwahrscheinlich'}"
    if name == "fremdsprachig":
        if not buch.sprache:
            return None
        fremd = sprachkuerzel(buch.sprache) != regeln.hauptsprache
        return f"Sprache {buch.sprache}" if fremd is wert else None
    if name == "gattung":
        return buch.gattung.capitalize() if buch.gattung in wert else None
    if name == "merkmal":
        treffer = [regeln.merkmale.get(m, m) for m in wert if m in buch.merkmale]
        return ", ".join(treffer) if treffer else None
    grenze = int(schwellen.wert(wert))  # jahr_vor oder jahr_ab
    if buch.jahr is None or (buch.jahr < grenze) != (name == "jahr_vor"):
        return None
    return f"erschienen {buch.jahr}, {'vor' if name == 'jahr_vor' else 'ab'} {grenze}"
