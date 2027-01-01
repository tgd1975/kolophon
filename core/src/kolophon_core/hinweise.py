"""Die Gründe eines Bestands aus den Vormerkungen von Hand, und wann ein Buch geprüft ist."""
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from .besondere import Grund, art_der_vormerkung
from .buch import Buch
from .korrekturen import Ereignis, einmalig

# Hindernisse, die sich nicht durch Warten lösen: Bis ein Mensch handelt, gilt das Buch als ungeprüft.
# Die Texte stehen so in `verkauf.hinweis`, und eine App erkennt sie daran (contracts/, `Hindernis`).
TITEL_FEHLT = "Titel eintragen"
VON_HAND = "Von Hand prüfen"


@dataclass(frozen=True)
class Pruefstand:
    geprueft: bool
    hindernis: str | None = None  # TITEL_FEHLT oder VON_HAND


def pruefstand(
    *, bekannt: bool, katalog_offen: bool, nachfotos_offen: bool, foto_gescheitert: bool,
    titel_bekannt: bool, antwort_brauchbar: bool | None,
) -> Pruefstand:
    """Was als „noch nicht geprüft“ gilt, an dieser einen Stelle.

    `bekannt`: Das Buch ist im Bestand. `katalog_offen`: Abfrage oder Wahl der
    Ausgabe stehen aus. `nachfotos_offen`: Hochgeladene Fotos zu diesem Buch sind noch nicht
    verarbeitet. `foto_gescheitert`: Ein Nachfoto oder eine Seite der Einzelaufnahme ließ sich
    endgültig nicht lesen; was darauf ist, hat niemand gesehen. `antwort_brauchbar`: None, solange
    die Einordnung zu den jetzigen Angaben aussteht; False, wenn keine brauchbare mehr kommt.
    """
    if not bekannt or katalog_offen or nachfotos_offen or antwort_brauchbar is None:
        return Pruefstand(False)  # Es kommt noch etwas: kein Hindernis, die App gäbe sonst frei
    if not titel_bekannt:
        return Pruefstand(False, TITEL_FEHLT)
    if foto_gescheitert or not antwort_brauchbar:
        return Pruefstand(False, VON_HAND)
    return Pruefstand(True)


@dataclass(frozen=True)
class Pruefung:
    """Gründe und Prüfstand eines Exemplars."""

    gruende: tuple[Grund, ...]  # die bisherigen und die neuen
    geprueft: bool  # nach `pruefstand`
    hindernis: str | None = None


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
    je = {(g.quelle, g.ausloeser): g for g in bisher}
    for g in sorted(neu, key=lambda g: (g.zeitpunkt, g.quelle, g.ausloeser)):
        schluessel = (g.quelle, g.ausloeser)
        if alt := je.get(schluessel):
            g = replace(g, zeitpunkt=min(alt.zeitpunkt, g.zeitpunkt))
        je[schluessel] = g
    return tuple(sorted(je.values(), key=lambda g: (g.zeitpunkt, g.quelle, g.ausloeser)))


def alle_gruende(
    buecher: Iterable[Buch],
    ereignisse: Mapping[str, Sequence[Ereignis]],
    *,
    bisher: Mapping[str, Sequence[Grund]],
    katalog_offen: Collection[str],
    nachfotos_offen: Collection[str],
    foto_gescheitert: Collection[str],
    eingeordnet: Collection[str],
    ungueltig: Collection[str],
) -> dict[str, Pruefung]:
    """Je Exemplar die Zeilen für `besondere` und der Prüfstand. Keine bisherige Zeile geht verloren.

    `ereignisse`: `ereignisse.je_exemplar`. `bisher`: je Exemplar die Zeilen in `besondere`.
    `katalog_offen`: Exemplare, deren Katalogabfrage noch aussteht. `nachfotos_offen`: mit
    hochgeladenen, noch nicht verarbeiteten Fotos. `foto_gescheitert`: mit einem endgültig
    gescheiterten Nachfoto oder einer solchen Seite der Einzelaufnahme. `eingeordnet`: mit einer
    brauchbaren Antwort von `buch_einordnen` zu den jetzigen Angaben. `ungueltig`: ohne sie,
    und es kommt auch keine mehr.

    Wann ein Buch geprüft ist, sagt `pruefstand`.
    """
    buecher = {buch.exemplar: buch for buch in buecher}
    ergebnis = {}
    for exemplar in sorted({*buecher, *ereignisse, *bisher}):
        brauchbar = True if exemplar in eingeordnet else False if exemplar in ungueltig else None
        stand = pruefstand(
            bekannt=exemplar in buecher, katalog_offen=exemplar in katalog_offen,
            nachfotos_offen=exemplar in nachfotos_offen,
            foto_gescheitert=exemplar in foto_gescheitert,
            titel_bekannt=exemplar in buecher and bool(buecher[exemplar].titel),
            antwort_brauchbar=brauchbar)
        gruende = vereinigt(
            bisher.get(exemplar, ()), gruende_von_hand(ereignisse.get(exemplar, ())))
        ergebnis[exemplar] = Pruefung(gruende, stand.geprueft, stand.hindernis)
    return ergebnis
