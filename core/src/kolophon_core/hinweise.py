"""Alle Hinweise eines Bestands: Regeln, Reihen, eigene Listen, KI und Vormerkungen von Hand."""
import math
import re
from collections.abc import Iterable, Mapping, Sequence

from .besondere import (
    Art, BesondereRegeln, Hinweis, art_der_vormerkung, besondere_hinweise, reihen_hinweise,
)
from .buch import Buch
from .korrekturen import Ereignis, einmalig
from .schwellen import Schwellen

# Geldbeträge in Texten der KI. Possessive Wiederholungen, damit nichts zurücklaufen muss.
_ZAHL = r"(?<![\d.,'])\d++(?:[.,']\d++)*+(?:,[-–]|\.[-–])?"
_MENGE = (rf"{_ZAHL}(?:\s*+(?:[-–]|bis)\s*+{_ZAHL})?"
          r"(?:\s*+(?:Mio\.?|Mrd\.?|Millionen|Million|Tausend|Tsd\.?))?")
# Zeichen und Kürzel stehen vor oder nach der Zahl
_KUERZEL = (r"(?:€|\$|£|₽|(?<![^\W\d_])(?:(?i:EUR|USD|CHF|GBP|RUB|Euro)|ATS|DM|öS|ÖS)"
            r"(?![^\W\d_]))")
# Diese Wörter nur nach der Zahl: „Mark Twain“ und „Franken“ sind sonst keine Beträge
_NACHGESTELLT = (r"(?i:Euros|Dollars?|Franken|Schilling|Mark|Pfund|Rubel|Rappen|Pfennige?"
                 r"|Groschen|Cent)(?![^\W\d_])")
_BETRAG = re.compile(rf"{_KUERZEL}\s*+{_MENGE}|{_MENGE}\s*+(?:{_KUERZEL}|{_NACHGESTELLT})")
_HOECHSTENS_ZEICHEN = 500  # Länge eines Textes laut contracts/
_UNBRAUCHBAR = "Angabe der KI unbrauchbar"
# Was `buch_einordnen` laut contracts/ nennen darf; einen Geldwert schätzt die KI nicht
_ARTEN_DER_KI = frozenset(Art) - {Art.GELD, Art.UNBESTIMMT}


def ki_hinweis(roh) -> Hinweis:
    """Ein Hinweis aus einer KI-Antwort. Auch ein ungültiger sperrt, mit Ersatzangaben."""
    roh = roh if isinstance(roh, Mapping) else {}
    art, sicherheit = roh.get("art"), roh.get("sicherheit")
    gueltig = isinstance(sicherheit, (int, float)) and math.isfinite(sicherheit)
    return Hinweis(
        Art(art) if art in tuple(_ARTEN_DER_KI) else Art.UNBESTIMMT,
        _ohne_betraege(roh.get("grund")),
        _ohne_betraege(roh.get("beleg")),
        sicherheit if gueltig and 0 <= sicherheit <= 1 else 0.0,
    )


def _ohne_betraege(text) -> str:
    text = text[:_HOECHSTENS_ZEICHEN].strip() if isinstance(text, str) else ""
    return _BETRAG.sub("[Betrag entfernt]", text) if text else _UNBRAUCHBAR


def hinweise_von_hand(ereignisse: Iterable[Ereignis]) -> tuple[Hinweis, ...]:
    """Jede Vormerkung eines Menschen ist ein eigener Grund. Sein Text bleibt, wie er ist."""
    hinweise = []
    for e in einmalig(e for e in ereignisse if e.feld == "vorgemerkt"):
        grund = e.wert[1] if isinstance(e.wert, tuple) and len(e.wert) == 2 else None
        if not (isinstance(grund, str) and grund.strip()):
            grund = "Von Hand vorgemerkt"
        hinweise.append(Hinweis(art_der_vormerkung(e.wert), grund, "Vormerkung von Hand", 1.0))
    return tuple(hinweise)


def alle_hinweise(
    buecher: Iterable[Buch],
    ki: Mapping[str, Sequence],
    regeln: BesondereRegeln,
    schwellen: Schwellen,
) -> dict[str, tuple[Hinweis, ...]]:
    """Je Exemplar, auch mit leerem Ergebnis. `buecher`: der ganze Bestand wegen der Reihen.

    `ki`: je Exemplar die `hinweise` aus `buch_einordnen`, wie geliefert. Vormerkungen von
    Hand fügt `bewertung.bewerte_exemplar` selbst hinzu (`hinweise_von_hand`).
    """
    buecher = list(buecher)
    reihen = reihen_hinweise(buecher, regeln)
    je: dict[str, tuple[Hinweis, ...]] = {}
    for buch in buecher:
        eigene = besondere_hinweise(buch, regeln, schwellen)
        je[buch.exemplar] = eigene + ((reihen[buch.exemplar],) if buch.exemplar in reihen else ())
    for exemplar, rohe in ki.items():
        je[exemplar] = je.get(exemplar, ()) + tuple(map(ki_hinweis, rohe))
    return je
