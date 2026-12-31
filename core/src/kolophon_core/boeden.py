"""Welcher Fund steht auf welchem Regalboden einer Aufnahme?

Beim Abfahren eines Kastens zeigt jedes Foto nur einen Ausschnitt. Die Bewegungsdaten,
aufaddiert, geben jeder Reihe eines Fotos eine Höhe im Kasten; Reihen auf gleicher Höhe sind
derselbe Boden, B1 ist der oberste.

Ohne Bewegungsdaten richtet sich jedes Foto an der Hauptreihe des vorigen aus: Nach dem Zeichen
„nächster Boden“ liegt seine Hauptreihe unmittelbar darunter (contracts/), sonst zeigt es
denselben Boden. Seine übrigen Reihen folgen darüber und darunter.
"""
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from statistics import median

from .funde import Fund
from .geometrie import flaechen_ueberlappung
from .schwellen import Schwellen


@dataclass(frozen=True)
class Bodenfund:
    fund: Fund  # `links` bis `unten` als Anteile des Bildes
    antwort: str  # Finde-Antwort, die den Fund lieferte
    zeitpunkt: datetime
    boden_im_bild: int


@dataclass(frozen=True)
class Bodenbild:
    bild: str
    bewegung_y: float | None  # seit dem Bild davor, Anteil der Bildhöhe, nach unten positiv
    funde: tuple[Bodenfund, ...]
    naechster_boden: bool = False  # zählt nur ohne Bewegung


@dataclass(frozen=True)
class Bodenlage:
    code: str  # das Etikett, sonst B1, B2, … von oben
    neben: int  # 0, außer bei einer angeschnittenen Nachbarreihe zu einem Etikett: ihre Nummer


@dataclass
class _Reihe:
    zaehlung: int  # `boden_im_bild`
    funde: list[Bodenfund]

    @property
    def mitte(self) -> float:
        return median((f.fund.oben + f.fund.unten) / 2 for f in self.funde)

    @property
    def hoehe(self) -> float:
        return max(f.fund.unten for f in self.funde) - min(f.fund.oben for f in self.funde)


def boeden(
    bilder: Sequence[Bodenbild], etikett: str | None, schwellen: Schwellen
) -> dict[str, Bodenlage]:
    """Je Fundkennung der Boden. `bilder` in Aufnahmereihenfolge."""
    reihen = [_reihen(b, schwellen) for b in bilder]
    hoehen = [r.hoehe for je_bild in reihen for r in je_bild]
    if not hoehen:
        return {}
    naehe = schwellen.neuer_boden_ab_bewegung * median(hoehen)

    hoch: list[float] = []  # je Boden seine Höhe im Kasten
    stehen: list[tuple[_Reihe, int]] = []  # Reihe und ihr Boden
    vorige: tuple[int, float] | None = None  # Hauptreihe davor: ihr Boden und ihre Höhe im Bild
    zeichen = 0  # „nächster Boden“, seit zuletzt eine Reihe zu sehen war
    lage = 0.0  # Höhe der Oberkante des Bilds
    for bild, je_bild in zip(bilder, reihen):
        ohne_bewegung = bild.bewegung_y is None
        lage += bild.bewegung_y or 0.0
        zeichen = zeichen + bild.naechster_boden if ohne_bewegung else 0
        if not je_bild:
            continue
        ganze = [_ganze_ruecken(r, schwellen) for r in je_bild]
        haupt = ganze.index(max(ganze))  # Die meisten ganzen Rücken; bei Gleichstand die höhere
        if ohne_bewegung and vorige:
            zugeordnet = _ausgerichtet(je_bild, ganze, haupt, vorige, zeichen, hoch, naehe)
            lage = hoch[zugeordnet[haupt]] - je_bild[haupt].mitte  # für Bilder mit Bewegung danach
        else:
            treffer = _treffer([lage + r.mitte for r in je_bild], hoch, naehe)
            if treffer:
                # Dieselben Böden wie zuvor: Was abweicht, ist Messfehler der Bewegung
                lage += median(hoch[t] - (lage + je_bild[i].mitte) for i, t in treffer.items())
            zugeordnet = []
            for i, reihe in enumerate(je_bild):
                if (boden := treffer.get(i)) is None:
                    boden = len(hoch)
                    hoch.append(lage + reihe.mitte)
                zugeordnet.append(boden)
        zeichen = 0
        vorige = zugeordnet[haupt], je_bild[haupt].mitte
        stehen += zip(je_bild, zugeordnet)

    von_oben = {t: nummer for nummer, t in enumerate(sorted(range(len(hoch)), key=hoch.__getitem__), 1)}
    nummern = {f.fund.kennung: von_oben[t] for reihe, t in stehen for f in reihe.funde}
    haupt = Counter(nummern.values()).most_common(1)[0][0]
    return {
        kennung: Bodenlage(etikett or f"B{n}", n if etikett and n != haupt else 0)
        for kennung, n in nummern.items()
    }


def _reihen(bild: Bodenbild, schwellen: Schwellen) -> list[_Reihe]:
    """Die Reihen eines Fotos von oben, auch über mehrere Antworten.

    Was sich mit einem früheren Fund überlappt, steht in dessen Reihe, egal wie die neue Antwort
    die Böden zählt. Der Rest folgt seinen Nachbarn in derselben Antwort.
    """
    je_antwort: dict[tuple, list[Bodenfund]] = {}
    for f in bild.funde:
        je_antwort.setdefault((f.zeitpunkt, f.antwort), []).append(f)
    reihen: list[_Reihe] = []
    for _, funde in sorted(je_antwort.items()):
        gleich: dict[str, int] = {}  # Fund -> Reihe des früheren an derselben Stelle
        for f in funde:
            anteile = [
                (flaechen_ueberlappung(f.fund, alt.fund), -i)
                for i, reihe in enumerate(reihen) for alt in reihe.funde
            ]
            anteil, i = max(anteile, default=(0.0, 0))
            if anteil >= schwellen.ueberlappung_mindestens:
                gleich[f.fund.kennung] = -i
        nachbarn: dict[int, Counter] = {}
        for f in funde:
            if f.fund.kennung in gleich:
                nachbarn.setdefault(f.boden_im_bild, Counter())[gleich[f.fund.kennung]] += 1
        neue: dict[int, _Reihe] = {}
        for f in sorted(funde, key=lambda f: (f.boden_im_bild, f.fund.kennung)):
            i = gleich.get(f.fund.kennung)
            if i is None and f.boden_im_bild in nachbarn:
                i = nachbarn[f.boden_im_bild].most_common(1)[0][0]
            if i is None:
                neue.setdefault(f.boden_im_bild, _Reihe(f.boden_im_bild, [])).funde.append(f)
            else:
                reihen[i].funde.append(f)
        reihen += neue.values()
    return sorted(reihen, key=lambda r: (r.mitte, r.zaehlung))


def _treffer(hoehen: list[float], boeden: list[float], naehe: float) -> dict[int, int]:
    """Reihe -> schon bekannter Boden auf ihrer Höhe; jeder Boden höchstens einmal je Foto."""
    paare = sorted(
        (abs(h - b), i, t)
        for i, h in enumerate(hoehen) for t, b in enumerate(boeden) if abs(h - b) <= naehe
    )
    treffer: dict[int, int] = {}
    for _, i, t in paare:
        if i not in treffer and t not in treffer.values():
            treffer[i] = t
    return treffer


def _ganze_ruecken(reihe: _Reihe, schwellen: Schwellen) -> int:
    """Wie viele Rücken ganz zu sehen sind; bei keinem ist die Reihe angeschnitten."""
    rand = schwellen.bildrand_hoechstens
    return sum(f.fund.oben > rand and f.fund.unten < 1 - rand for f in reihe.funde)


def _ausgerichtet(
    reihen: list[_Reihe], ganze: list[int], haupt: int, vorige: tuple[int, float], zeichen: int,
    hoch: list[float], naehe: float,
) -> list[int]:
    """Ohne Bewegung: je Reihe ihr Boden, von einer Ankerreihe aus nach oben und unten."""
    boden, mitte = vorige
    if zeichen:
        anker = haupt
        for _ in range(zeichen):
            boden = _nachbar(hoch, boden, 1)
    else:
        # Derselbe Platz: Die Reihe auf der Höhe der vorigen Hauptreihe ist ihr Boden
        anker = min((i for i in range(len(reihen)) if ganze[i] or not ganze[haupt]),
                    key=lambda i: abs(reihen[i].mitte - mitte))
        if abs(reihen[anker].mitte - mitte) > naehe:
            anker = haupt
    zugeordnet = [boden] * len(reihen)
    for i in range(anker + 1, len(reihen)):
        zugeordnet[i] = _nachbar(hoch, zugeordnet[i - 1], 1)
    for i in reversed(range(anker)):
        zugeordnet[i] = _nachbar(hoch, zugeordnet[i + 1], -1)
    return zugeordnet


def _nachbar(hoch: list[float], boden: int, richtung: int) -> int:
    """Der Boden unmittelbar darunter (1) oder darüber (-1); gibt es keinen, entsteht er."""
    weiter = [t for t, h in enumerate(hoch) if (h - hoch[boden]) * richtung > 0]
    if weiter:
        return min(weiter, key=lambda t: abs(hoch[t] - hoch[boden]))
    hoch.append(hoch[boden] + richtung)
    return len(hoch) - 1
