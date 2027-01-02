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
    # Die Antworten einer Aufnahme kommen im selben Aufruf; None: nichts darüber bekannt
    aufnahme: str | None = None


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
    Zuordnungen, sie bleiben. `neue_kennung` bildet die Exemplarkennung aus der Kennung
    des ältesten Funds. Die Antworten werden nach Zeit und Kennung zugeordnet; so ergeben
    schrittweises und vollständiges Rechnen dasselbe, solange jede Aufnahme ganz kommt.
    Steht ein Anschnitt vor dem ganzen Buch, schließt er sich ihm nach der letzten Antwort
    seiner Aufnahme an.
    """
    zuordnung = dict(bisher)
    frueher: dict[str, list[Fund]] = {}  # alle früheren Funde je Bild
    juengste: dict[str, tuple[Fund, ...]] = {}  # die neueste Antwort je Bild
    je_kennung = {a.kennung: a for a in antworten}
    der_reihe_nach = sorted(je_kennung.values(), key=lambda a: (a.zeitpunkt, a.kennung))
    # Schon Zugeordnetes steht für den Vergleich zwischen Bildern von Anfang an bereit: Die
    # Antwort einer zweiten Aufnahme kann gleich alt sein oder älter einsortiert werden
    for antwort in der_reihe_nach:
        if bekannt := tuple(f for f in eindeutig(antwort.funde) if f.kennung in bisher):
            juengste[bekannt[0].foto] = bekannt
    noch = Counter(a.aufnahme for a in der_reihe_nach)  # je Aufnahme die Antworten, die fehlen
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
                anderswo = sorted(
                    {zuordnung[k] for k in gruppen.get(fund.kennung, ()) if k in zuordnung}
                    - vergeben)
                zuordnung[fund.kennung] = (
                    anderswo[0] if anderswo else neue_kennung(fund.kennung))
                vergeben.add(zuordnung[fund.kennung])

        noch[antwort.aufnahme] -= 1
        if antwort.aufnahme is not None and not noch[antwort.aufnahme]:
            _anschnitte_aufloesen(
                zuordnung, set(bisher.values()), antwort.aufnahme, der_reihe_nach,
                lambda: _gruppen(juengste, bilder, schwellen, grenzen), schwellen)
    return zuordnung


def _anschnitte_aufloesen(
    zuordnung: dict[str, str],
    bisherige: set[str],
    aufnahme: str,
    antworten: Sequence[Antwort],
    gruppen: Callable[[], Mapping[str, tuple[str, ...]]],
    schwellen: Schwellen,
) -> None:
    """Ein neues Exemplar, das nur aus Anschnitten dieser Aufnahme besteht, geht in dem auf, das
    denselben Rücken ganz zeigt. Schon vergebene Exemplare bleiben.
    """
    je_antwort = [[f.kennung for f in eindeutig(a.funde)] for a in antworten]
    anschnitte = {
        f.kennung for a in antworten for f in eindeutig(a.funde)
        if am_rand(f, schwellen.bildrand_hoechstens).angeschnitten}
    hiesige = {f.kennung for a in antworten if a.aufnahme == aufnahme for f in eindeutig(a.funde)}
    eigene: dict[str, list[str]] = {}
    for kennung, exemplar in zuordnung.items():
        eigene.setdefault(exemplar, []).append(kennung)

    offen = sorted(
        (exemplar, teile) for exemplar, teile in eigene.items()
        if exemplar not in bisherige and (anschnitte & hiesige).issuperset(teile))
    if not offen:
        return
    je_ruecken = gruppen()
    for exemplar, teile in offen:
        ziele = Counter(
            zuordnung[k] for f in teile for k in je_ruecken.get(f, ())
            if k not in anschnitte and zuordnung.get(k) not in (None, exemplar))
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
