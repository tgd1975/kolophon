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


# Hindernisse, die sich nicht durch Warten lösen: Bis ein Mensch handelt, gilt das Buch als ungeprüft.
# Die Texte stehen so in `verkauf.hinweis`.
TITEL_FEHLT = "Titel eintragen"
VON_HAND = "Von Hand prüfen"


@dataclass(frozen=True)
class Pruefstand:
    geprueft: bool
    hindernis: str | None = None  # TITEL_FEHLT oder VON_HAND


def pruefstand(
    *, bekannt: bool, katalog_offen: bool, nachfotos_offen: bool, nachfoto_gescheitert: bool,
    titel_bekannt: bool, antwort_brauchbar: bool | None,
) -> Pruefstand:
    """Was als „noch nicht geprüft“ gilt, an dieser einen Stelle.

    `bekannt`: Die Regeln haben das Buch gesehen. `katalog_offen`: Abfrage oder Wahl der
    Ausgabe stehen aus. `nachfotos_offen`: Hochgeladene Fotos zu diesem Buch sind noch nicht
    verarbeitet. `nachfoto_gescheitert`: Eines ließ sich endgültig nicht lesen; was darauf ist,
    hat niemand gesehen. `antwort_brauchbar`: None, solange die Antwort zu den jetzigen Angaben
    aussteht; False, wenn sie nicht brauchbar ist oder keine mehr kommt.
    """
    if not bekannt or katalog_offen or nachfotos_offen:
        return Pruefstand(False)  # Es kommt noch etwas
    if not titel_bekannt:  # Ohne ihn greifen Listen, Reihen und Alter ins Leere
        return Pruefstand(False, TITEL_FEHLT)
    if antwort_brauchbar is None:
        return Pruefstand(False)
    if nachfoto_gescheitert or not antwort_brauchbar:
        return Pruefstand(False, VON_HAND)
    return Pruefstand(True)


@dataclass(frozen=True)
class Pruefung:
    """Was die Prüfung auf besondere Bücher zu einem Exemplar ergab."""

    gruende: tuple[Grund, ...]  # die bisherigen und die neuen
    geprueft: bool  # nach `pruefstand`
    hindernis: str | None = None
    antwort_steht_aus: bool = False  # die KI antwortet noch: Das Hindernis entscheidet noch niemand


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
    """Je Quelle und Auslöser eine Zeile: der neue Inhalt, der älteste Zeitpunkt.

    Was die KI zu diesem Buch schon genannt hat (Art und Text), kommt unter keinem neuen
    Auslöser dazu: Sonst brächte jedes erneute Fragen dieselbe Aussage noch einmal.
    Vorhandene Zeilen bleiben alle.
    """
    je = {(g.quelle, g.ausloeser): g for g in bisher}
    genannt = {(g.art, g.grund) for g in je.values() if g.quelle == "ki"}
    for g in sorted(neu, key=lambda g: (g.zeitpunkt, g.quelle, g.ausloeser)):
        schluessel = (g.quelle, g.ausloeser)
        if alt := je.get(schluessel):
            g = replace(g, zeitpunkt=min(alt.zeitpunkt, g.zeitpunkt))
        elif g.quelle == "ki":
            if (g.art, g.grund) in genannt:
                continue
            genannt.add((g.art, g.grund))
        je[schluessel] = g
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
    nachfotos_offen: Collection[str],
    nachfoto_gescheitert: Collection[str],
    ungueltig: Collection[str],
) -> dict[str, Pruefung]:
    """Je Exemplar die Zeilen für `besondere`. Keine bisherige geht verloren.

    `buecher`: der ganze Bestand wegen der Reihen. `ki`: je Exemplar die Antworten.
    `ereignisse`: `ereignisse.je_exemplar`. `zeitpunkte`: je Buch die Zeit der jüngsten
    Eingabe, für neue Gründe aus Regeln. `bisher`: je Exemplar die Zeilen in `besondere`.
    `katalog_offen`: Exemplare, deren Katalogabfrage noch aussteht. `nachfotos_offen`: mit
    hochgeladenen, noch nicht verarbeiteten Fotos. `nachfoto_gescheitert`: mit einem endgültig
    gescheiterten Nachfoto. `ungueltig`: Zu den jetzigen Angaben kam
    keine Antwort, die passt, und es kommt auch keine mehr.

    Wann ein Buch geprüft ist, sagt `pruefstand`.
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
        brauchbar = False if exemplar in ungueltig else None
        for antwort in einmalig(ki.get(exemplar, ())):
            rohe = antwort.hinweise if isinstance(antwort.hinweise, (list, tuple)) else None
            gelesen = [ki_hinweis(roh) for roh in rohe or ()]
            if antwort.gilt:
                brauchbar = rohe is not None and None not in gelesen
            neu += [
                Grund(h.art, antwort.zeitpunkt, "ki", f"{antwort.kennung}/{platz}",
                      h.grund, h.beleg, h.sicherheit)
                for platz, h in enumerate(gelesen) if h is not None
            ]
        stand = pruefstand(
            bekannt=exemplar in buecher, katalog_offen=exemplar in katalog_offen,
            nachfotos_offen=exemplar in nachfotos_offen,
            nachfoto_gescheitert=exemplar in nachfoto_gescheitert,
            titel_bekannt=exemplar in buecher and bool(buecher[exemplar].titel),
            antwort_brauchbar=brauchbar)
        neu += gruende_von_hand(ereignisse.get(exemplar, ()))
        ergebnis[exemplar] = Pruefung(
            vereinigt(bisher.get(exemplar, ()), neu), stand.geprueft, stand.hindernis, brauchbar is None)
    return ergebnis
