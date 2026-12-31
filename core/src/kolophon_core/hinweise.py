"""Die Gründe eines Bestands: Regeln, Reihen, eigene Listen, KI und Vormerkungen von Hand."""
import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from .besondere import (
    Art, BesondereRegeln, Grund, Hinweis, art_der_vormerkung, besondere_hinweise, reihen_hinweise,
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
# Eine Zahl nach diesen Wörtern zählt Bände: „Band 3 Mark Twain“
_ZAEHLUNG = r"(?<!Band )(?<!Bände )(?<!Bd\. )(?<!Teil )(?<!Heft )(?<!Nr\. )"
_BETRAG = re.compile(rf"{_KUERZEL}\s*+{_MENGE}|{_MENGE}\s*+{_KUERZEL}"
                     rf"|{_ZAEHLUNG}{_MENGE}\s*+{_NACHGESTELLT}")
_HOECHSTENS_ZEICHEN = 500  # Länge eines Textes laut contracts/
# Was `buch_einordnen` laut contracts/ nennen darf; einen Geldwert schätzt die KI nicht
_ARTEN_DER_KI = frozenset(Art) - {Art.GELD, Art.UNBESTIMMT}


@dataclass(frozen=True)
class Einordnung:
    """Eine Antwort von `buch_einordnen` zu einem Exemplar."""

    kennung: str
    zeitpunkt: datetime
    hinweise: object  # wie geliefert; None, wenn die Antwort nicht lesbar war
    gilt: bool = True  # False: Ihre Gründe bleiben, über die Prüfung sagt sie nichts mehr


@dataclass(frozen=True)
class Pruefung:
    """Was die Prüfung auf besondere Bücher zu einem Exemplar ergab."""

    gruende: tuple[Grund, ...]  # die bisherigen und die neuen
    geprueft: bool  # die jüngste geltende Antwort von `buch_einordnen` war brauchbar


def ki_hinweis(roh) -> Hinweis | None:
    """Ein Hinweis aus einer KI-Antwort, ohne Geldbeträge. None: unbrauchbar."""
    if not isinstance(roh, Mapping):
        return None
    art, grund, beleg, sicherheit = map(roh.get, ("art", "grund", "beleg", "sicherheit"))
    if art not in tuple(_ARTEN_DER_KI) or isinstance(sicherheit, bool):
        return None
    if not (isinstance(sicherheit, (int, float)) and 0 <= sicherheit <= 1):
        return None
    grund, beleg = _ohne_betraege(grund), _ohne_betraege(beleg)
    return Hinweis(Art(art), grund, beleg, sicherheit) if grund and beleg else None


def _ohne_betraege(text) -> str:
    text = text[:_HOECHSTENS_ZEICHEN].strip() if isinstance(text, str) else ""
    return _BETRAG.sub("[Betrag entfernt]", text)


def gruende_von_hand(ereignisse: Iterable[Ereignis]) -> tuple[Grund, ...]:
    """Jede Vormerkung eines Menschen ist ein eigener Grund. Sein Text bleibt, wie er ist."""
    gruende = []
    for e in einmalig(e for e in ereignisse if e.feld == "vorgemerkt"):
        text = e.wert[1] if isinstance(e.wert, tuple) and len(e.wert) == 2 else None
        if not (isinstance(text, str) and text.strip()):
            text = None
        gruende.append(Grund(art_der_vormerkung(e.wert), e.zeitpunkt, "hand", e.kennung, text))
    return tuple(gruende)


def vereinigt(bisher: Iterable[Grund], neu: Iterable[Grund]) -> tuple[Grund, ...]:
    """Je Quelle und Auslöser eine Zeile: der neue Inhalt, der älteste Zeitpunkt."""
    je: dict[tuple[str, str], Grund] = {}
    for g in (*bisher, *neu):
        alt = je.get((g.quelle, g.ausloeser))
        if alt is not None:
            g = replace(g, zeitpunkt=min(alt.zeitpunkt, g.zeitpunkt))
        je[g.quelle, g.ausloeser] = g
    return tuple(sorted(je.values(), key=lambda g: (g.zeitpunkt, g.quelle, g.ausloeser)))


def alle_gruende(
    buecher: Iterable[Buch],
    ki: Mapping[str, Sequence[Einordnung]],
    ereignisse: Mapping[str, Sequence[Ereignis]],
    regeln: BesondereRegeln,
    schwellen: Schwellen,
    *,
    zeitpunkte: Mapping[str, datetime],
    bisher: Mapping[str, Sequence[Grund]],
    katalog_offen: Collection[str],
) -> dict[str, Pruefung]:
    """Je Exemplar die Zeilen für `besondere`. Keine bisherige geht verloren.

    `buecher`: der ganze Bestand wegen der Reihen. `ki`: je Exemplar die Antworten.
    `ereignisse`: `ereignisse.je_exemplar`. `zeitpunkte`: je Buch die Zeit der jüngsten
    Eingabe, für neue Gründe aus Regeln. `bisher`: je Exemplar die Zeilen in `besondere`.
    `katalog_offen`: Exemplare, deren Katalogabfrage noch aussteht.

    Geprüft ist ein Buch erst, wenn die Regeln es gesehen haben, die Kataloge geantwortet
    haben und die jüngste geltende KI-Antwort brauchbar ist.
    """
    buecher = {buch.exemplar: buch for buch in buecher}
    reihen = reihen_hinweise(buecher.values(), regeln)
    ergebnis = {}
    for exemplar in sorted({*buecher, *ki, *ereignisse, *bisher}):
        neu = []
        if exemplar in buecher:
            aus_regeln = besondere_hinweise(buecher[exemplar], regeln, schwellen)
            aus_regeln += (reihen[exemplar],) if exemplar in reihen else ()
            neu += [
                # Die Art gehört zum Schlüssel: Eine andere ist ein neuer Grund
                Grund(h.art, zeitpunkte[exemplar], "regel", f"{h.art}/{h.regel}",
                      h.grund, h.beleg, h.sicherheit)
                for h in aus_regeln
            ]
        geprueft = False
        for antwort in einmalig(ki.get(exemplar, ())):
            rohe = antwort.hinweise if isinstance(antwort.hinweise, (list, tuple)) else None
            gelesen = [ki_hinweis(roh) for roh in rohe or ()]
            if antwort.gilt:
                geprueft = rohe is not None and None not in gelesen
            neu += [
                Grund(h.art, antwort.zeitpunkt, "ki", f"{antwort.kennung}/{platz}",
                      h.grund, h.beleg, h.sicherheit)
                for platz, h in enumerate(gelesen) if h is not None
            ]
        geprueft = geprueft and exemplar in buecher and exemplar not in katalog_offen
        neu += gruende_von_hand(ereignisse.get(exemplar, ()))
        ergebnis[exemplar] = Pruefung(vereinigt(bisher.get(exemplar, ()), neu), geprueft)
    return ergebnis
