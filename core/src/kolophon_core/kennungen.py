"""Welcher Fund gehört zu welchem Exemplar? Exemplare bleiben (contracts/, „Wiederholbar“)."""
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from .ausrichtung import Foto
from .boden import lies_boden
from .funde import Fund, am_rand, eindeutig
from .geometrie import flaechen_ueberlappung
from .schwellen import Grenzen, Schwellen


@dataclass(frozen=True)
class Antwort:
    """Eine Finde-Antwort (`ki_antwort_finden`): die Funde eines Fotos."""

    kennung: str
    zeitpunkt: datetime  # `gefunden`
    funde: tuple[Fund, ...]  # `links` bis `unten` als Anteile des Bildes
    aufnahme: str  # die ersten Antworten je Bild einer Aufnahme kommen im selben Aufruf


def exemplare_zuordnen(
    antworten: Iterable[Antwort],
    bilder: Sequence[str],
    bisher: Mapping[str, str],
    neue_kennung: Callable[[str], str],
    schwellen: Schwellen,
    grenzen: Grenzen,
) -> dict[str, str]:
    """Exemplar je Fundkennung, für alle Antworten eines Bodens.

    `bilder`: die Bildkennungen in Aufnahmereihenfolge. `bisher`: schon vergebene
    Zuordnungen, sie bleiben. `neue_kennung` bildet die Kennung eines neuen Exemplars aus der
    Kennung des Funds, der es anlegt. Die Antworten werden nach Zeit und Kennung zugeordnet; so
    ergeben schrittweises und vollständiges Rechnen dasselbe, solange die erste Antwort zu jedem
    Bild einer Aufnahme im selben Aufruf kommt.

    Ist die zugeordnet, geht ein neues Exemplar, das allein aus Anschnitten dieser ersten
    Antworten besteht, in dem auf, das denselben Rücken ganz zeigt; dessen Kennung bleibt.
    Zeigt erst eine spätere Aufnahme das Buch ganz, bleiben beide.
    """
    zuordnung = dict(bisher)
    frueher: dict[str, list[Fund]] = {}  # alle früheren Funde je Bild
    juengste: dict[str, tuple[Fund, ...]] = {}  # die neueste Antwort je Bild
    je_kennung = {a.kennung: a for a in antworten}
    der_reihe_nach = sorted(je_kennung.values(), key=lambda a: (a.zeitpunkt, a.kennung))
    anschnitte, ganze = set(), set()
    for antwort in der_reihe_nach:
        for f in eindeutig(antwort.funde):
            am_bildrand = am_rand(f, schwellen.bildrand_hoechstens).angeschnitten
            (anschnitte if am_bildrand else ganze).add(f.kennung)
    # Schon Zugeordnetes steht für den Vergleich zwischen Bildern von Anfang an bereit: Die
    # Antwort einer zweiten Aufnahme kann gleich alt sein oder älter einsortiert werden
    for antwort in der_reihe_nach:
        if bekannt := tuple(f for f in eindeutig(antwort.funde) if f.kennung in bisher):
            juengste[bekannt[0].foto] = bekannt
    erste: dict[tuple[str, str], Antwort] = {}  # je Aufnahme und Bild
    for antwort in der_reihe_nach:
        if funde := eindeutig(antwort.funde):
            erste.setdefault((antwort.aufnahme, funde[0].foto), antwort)
    noch = Counter(aufnahme for aufnahme, _ in erste)  # je Aufnahme die Bilder, die fehlen
    for antwort in der_reihe_nach:
        funde = eindeutig(antwort.funde)
        if funde:
            bild = funde[0].foto
            vergeben = {zuordnung[f.kennung] for f in funde if f.kennung in zuordnung}

            # Zuerst: der frühere Fund im selben Bild, der sich am stärksten überlappt
            kandidaten = []
            for fund in funde:
                if fund.kennung in zuordnung:
                    continue
                for alt in frueher.get(bild, ()):
                    anteil = flaechen_ueberlappung(fund, alt)
                    if anteil >= schwellen.ueberlappung_mindestens:
                        kandidaten.append((-anteil, zuordnung[alt.kennung], fund.kennung))
            for _, exemplar, kennung in sorted(kandidaten):
                if kennung not in zuordnung and exemplar not in vergeben:
                    zuordnung[kennung] = exemplar
                    vergeben.add(exemplar)

            juengste[bild] = tuple(funde)
            frueher.setdefault(bild, []).extend(funde)
            offen = [f for f in funde if f.kennung not in zuordnung]
            # Erst sonst: derselbe Rücken auf einem anderen Bild, sonst ein neues Exemplar
            gruppen = _gruppen(juengste, bilder, schwellen, grenzen) if offen else {}
            for fund in offen:
                anderswo = {
                    zuordnung[k] for k in gruppen.get(fund.kennung, ()) if k in zuordnung
                } - vergeben
                if anderswo:  # Wer den Rücken schon ganz gesehen hat, geht vor
                    mit_ganzem = {zuordnung[k] for k in ganze if k in zuordnung}
                    zuordnung[fund.kennung] = min(anderswo, key=lambda e: (e not in mit_ganzem, e))
                else:
                    zuordnung[fund.kennung] = neue_kennung(fund.kennung)
                vergeben.add(zuordnung[fund.kennung])

            # Spätere Antworten zählen nicht: Sie kommen auch schrittweise erst danach
            if erste[antwort.aufnahme, bild] is antwort:
                noch[antwort.aufnahme] -= 1
                if not noch[antwort.aufnahme]:
                    hiesige = {
                        f.kennung for (aufnahme, _), a in erste.items()
                        if aufnahme == antwort.aufnahme for f in eindeutig(a.funde)}
                    _anschnitte_aufloesen(
                        zuordnung, set(bisher.values()), anschnitte, hiesige & anschnitte,
                        der_reihe_nach, lambda: _gruppen(juengste, bilder, schwellen, grenzen))
    return zuordnung


def _anschnitte_aufloesen(
    zuordnung: dict[str, str],
    bisherige: set[str],
    anschnitte: set[str],
    hiesige: set[str],
    antworten: Sequence[Antwort],
    gruppen: Callable[[], Mapping[str, tuple[str, ...]]],
) -> None:
    """Ein neues Exemplar, das nur aus `hiesige` Anschnitten besteht, geht in dem auf, das
    denselben Rücken ganz zeigt. Schon vergebene Exemplare bleiben.
    """
    eigene: dict[str, list[str]] = {}
    for kennung, exemplar in zuordnung.items():
        eigene.setdefault(exemplar, []).append(kennung)
    offen = sorted(
        (exemplar, teile) for exemplar, teile in eigene.items()
        if exemplar not in bisherige and hiesige.issuperset(teile))
    if not offen:
        return
    je_antwort = [[f.kennung for f in eindeutig(a.funde)] for a in antworten]
    je_ruecken = gruppen()
    for exemplar, teile in offen:
        ziele = Counter(
            zuordnung[k] for f in teile for k in je_ruecken.get(f, ()) if k not in anschnitte)
        for ziel, _ in sorted(ziele.items(), key=lambda z: (-z[1], z[0])):
            # Je Antwort höchstens ein Fund je Exemplar
            if not any({exemplar, ziel} <= {zuordnung.get(k) for k in a} for a in je_antwort):
                zuordnung.update(dict.fromkeys(teile, ziel))
                break


def _gruppen(
    juengste: Mapping[str, tuple[Fund, ...]],
    bilder: Sequence[str],
    schwellen: Schwellen,
    grenzen: Grenzen,
) -> dict[str, tuple[str, ...]]:
    """Je Fundkennung alle Funde, die denselben Rücken zeigen."""
    fotos = [Foto(b, juengste[b]) for b in dict.fromkeys(bilder) if b in juengste]
    return {
        kennung: ruecken.funde
        for abschnitt in lies_boden(fotos, schwellen, grenzen).abschnitte
        for ruecken in abschnitt.ruecken
        for kennung in ruecken.funde
    }
