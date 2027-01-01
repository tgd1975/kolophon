"""Aus den Angaben zu einem Exemplar (Spalten wie in contracts/) wird ein `Buch`."""
from collections.abc import Iterable, Mapping

from .buch import Buch
from .korrekturen import Angabe, Ereignis, KiAngabe, aktueller_stand
from .vergleich import lesbar, sprachkuerzel
from .verkaufsregeln import GATTUNGEN

# Diese Funde der KI vergisst keine spätere Antwort: Sie schicken ein Buch ins Antiquariat
_BLEIBENDE_MERKMALE = frozenset({"sammlung", "erstausgabe_moeglich"})
_JAHRE = range(1000, 2101)  # contracts/: andere Jahre aus Katalog oder KI gelten als leer


def buch_aus_angaben(
    exemplar: str, ki_angaben: Iterable[KiAngabe], ereignisse: Iterable[Ereignis]
) -> Buch:
    """Leeres und Unbrauchbares bleibt leer."""
    ki_angaben = list(ki_angaben)
    ereignisse = list(ereignisse)
    stand = aktueller_stand(ki_angaben, ereignisse)

    def wert(feld):
        return stand[feld].wert if feld in stand else None

    def text(feld):
        inhalt = wert(feld)
        return lesbar(inhalt) if isinstance(inhalt, str) else None

    def texte(feld):
        inhalt = wert(feld)
        if not isinstance(inhalt, (tuple, list)):
            return ()
        return tuple(t for t in inhalt if isinstance(t, str) and lesbar(t))

    def zahl(feld):
        inhalt = wert(feld)
        return inhalt if isinstance(inhalt, int) and not isinstance(inhalt, bool) else None

    def jahr(feld):
        inhalt = zahl(feld)
        return inhalt if inhalt is not None and inhalt in _JAHRE else None

    merkmale = set(texte("merkmale"))
    for angabe in ki_angaben:
        if angabe.feld == "merkmale" and isinstance(angabe.wert, (tuple, list)):
            merkmale |= _BLEIBENDE_MERKMALE.intersection(
                m for m in angabe.wert if isinstance(m, str))
    if wert("zustand") == "beschaedigt":
        merkmale.add("beschaedigt")

    gescannt = gescannte_isbn(ereignisse)
    gattung = wert("gattung")
    return Buch(
        exemplar,
        titel=text("titel"),
        autoren=texte("autoren"),
        sprache=sprachkuerzel(text("sprache")) or None,
        jahr=jahr("druckjahr") or jahr("erscheinungsjahr"),
        isbn=gescannt or text("isbn"),
        # Ein Mensch hat die ISBN geleert: Das Buch hat keine
        ohne_isbn=not gescannt and "isbn" in stand and stand["isbn"].bestaetigt
        and wert("isbn") is None,
        gattung=gattung if gattung in GATTUNGEN else None,
        merkmale=frozenset(merkmale),
        reihe=text("reihe"),
        band=text("band"),
    )


def gescannte_isbn(ereignisse: Iterable[Ereignis]) -> str | None:
    """Vom Barcode, außer ein Mensch hat die ISBN danach geleert oder anders korrigiert.

    Eine bestätigte Ausgabe zählt nicht als Korrektur, egal ob vorher oder nachher: Sie nennt
    oft die ISBN einer anderen Auflage. Sie kommt als mehrere Angaben mit einer Kennung.
    """
    ereignisse = list(ereignisse)
    ausgaben = {e.kennung for e in ereignisse if e.feld == "ausgabe"}

    def juengstes(feld):
        passend = [e for e in ereignisse if e.feld == feld and e.kennung not in ausgaben]
        return max(passend, key=lambda e: (e.zeitpunkt, e.kennung), default=None)

    scan, korrektur = juengstes("isbn_gescannt"), juengstes("isbn")
    if scan is None:
        return None
    if korrektur and korrektur.wert != scan.wert \
            and (korrektur.zeitpunkt, korrektur.kennung) > (scan.zeitpunkt, scan.kennung):
        return None
    return scan.wert
