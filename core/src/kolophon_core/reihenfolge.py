"""Der Reihe nach zuordnen, wenn die Lage der Bilder nicht passt (contracts/, „Umgestellt oder
doppelt“, Regel 2): zwischen denselben schon zugeordneten Nachbarn, eins zu eins."""
from collections.abc import Callable, Mapping, Sequence

# passt(neu, alt) -> Güte, oder None: diese beiden nie
Passt = Callable[[int, int], float | None]


def _nachbarn(anker: Mapping[int, int]) -> list[tuple[int, int]]:
    """Die längste Kette zugeordneter Paare, deren Reihenfolge auf beiden Seiten stimmt."""
    paare = sorted(anker.items())
    ketten: list[list[tuple[int, int]]] = []
    for paar in paare:
        vorher = max((k for k in ketten if k[-1][1] < paar[1]), key=len, default=[])
        ketten.append([*vorher, paar])
    return max(ketten, key=len, default=[])


def _gereiht(neu: range, alt: range, passt: Passt) -> dict[int, int]:
    """Verschieden viele: möglichst viele Paare in gleicher Reihenfolge, dann die besten."""
    beste = {(i, j): (0, 0.0, {}) for i in range(len(neu) + 1) for j in range(len(alt) + 1)}
    for i, n in enumerate(neu, start=1):
        for j, a in enumerate(alt, start=1):
            wahl = max(beste[i - 1, j], beste[i, j - 1], key=lambda w: w[:2])
            if (guete := passt(n, a)) is not None:
                zahl, summe, paare = beste[i - 1, j - 1]
                # Bei sonst Gleichem das Paar, das ähnlich weit vorne in der Lücke steht
                naehe = 1 - abs(i / len(neu) - j / len(alt))
                kandidat = (zahl + 1, summe + guete + naehe / 100, {**paare, n: a})
                wahl = max(wahl, kandidat, key=lambda w: w[:2])
            beste[i, j] = wahl
    return beste[len(neu), len(alt)][2]


def der_reihe_nach(
    neu: int, alt: int, anker: Mapping[int, int], passt: Passt
) -> dict[int, int]:
    """`neu` Rücken der Aufnahme und `alt` Bücher des Fachs, beide von links gezählt.

    `anker`: schon Zugeordnetes, neu -> alt. Fachrand und Kastenrand zählen als Nachbarn.
    Zurück kommen nur die neuen Paare.
    """
    vergeben_neu, vergeben_alt = set(anker), set(anker.values())
    grenzen = [(-1, -1), *_nachbarn(anker), (neu, alt)]
    ergebnis: dict[int, int] = {}
    for (n0, a0), (n1, a1) in zip(grenzen, grenzen[1:]):
        offen_neu = [n for n in range(n0 + 1, n1) if n not in vergeben_neu]
        offen_alt = [a for a in range(a0 + 1, a1) if a not in vergeben_alt]
        if not offen_neu or not offen_alt:
            continue
        if len(offen_neu) == len(offen_alt):
            ergebnis |= {n: a for n, a in zip(offen_neu, offen_alt) if passt(n, a) is not None}
        else:
            paare = _gereiht(
                range(len(offen_neu)), range(len(offen_alt)),
                lambda i, j: passt(offen_neu[i], offen_alt[j]))
            ergebnis |= {offen_neu[i]: offen_alt[j] for i, j in paare.items()}
    return ergebnis


def _weg(n: int, alt: Sequence[int], paare: dict[int, int], passt: Passt, besucht: set[int]) -> bool:
    """Findet `n` ein Buch, auch wenn dafür andere auf ein anderes rücken?"""
    vergeben = {a: m for m, a in paare.items()}
    for a in alt:
        if a in besucht or passt(n, a) is None:
            continue
        besucht.add(a)
        if a not in vergeben or _weg(vergeben[a], alt, paare, passt, besucht):
            paare[n] = a
            return True
    return False


def ergaenzt(
    neu: Sequence[int], alt: Sequence[int], paare: Mapping[int, int], passt: Passt
) -> dict[int, int]:
    """Was neben `paare` übrig ist, erst der Reihe nach, dann über die Reihe hinweg: Übrig
    bleibt nur, wofür es zu wenige Bücher gibt oder keines passt."""
    paare = dict(paare)
    freie = [n for n in neu if n not in paare]
    frei_alt = [a for a in alt if a not in paare.values()]
    gereiht = _gereiht(
        range(len(freie)), range(len(frei_alt)), lambda i, j: passt(freie[i], frei_alt[j]))
    paare |= {freie[i]: frei_alt[j] for i, j in gereiht.items()}
    for n in neu:
        if n not in paare:
            _weg(n, alt, paare, passt, set())
    return paare


def zusammengefuegt(folgen: Sequence[Sequence[str]]) -> list[str]:
    """Aus mehreren Folgen eine, die erste gilt. Wer in ihr fehlt, kommt hinter den Nachbarn,
    den er in einer späteren links neben sich hat."""
    ergebnis: list[str] = []
    for folge in folgen:
        davor, vorne = None, []  # vorne: noch ohne linken Nachbarn
        for x in folge:
            if x in ergebnis:
                if davor is None:
                    ergebnis[ergebnis.index(x):ergebnis.index(x)] = vorne
                    vorne = []
                davor = x
            elif davor is None:
                vorne.append(x)
            else:
                ergebnis.insert(ergebnis.index(davor) + 1, x)
                davor = x
        ergebnis.extend(vorne)  # keiner davon war bekannt
    return ergebnis
