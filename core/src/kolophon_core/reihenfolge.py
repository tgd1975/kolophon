"""Der Reihe nach zuordnen, wenn die Lage der Bilder nicht passt (contracts/, „Umgestellt oder
doppelt“, Regel 2): zwischen denselben schon zugeordneten Nachbarn, eins zu eins."""
from collections.abc import Callable, Mapping

# passt(neu, alt, gleich_viele) -> Güte, oder None: diese beiden nie
Passt = Callable[[int, int, bool], float | None]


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
            if (guete := passt(n, a, False)) is not None:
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
            ergebnis |= {
                n: a for n, a in zip(offen_neu, offen_alt) if passt(n, a, True) is not None}
        else:
            paare = _gereiht(
                range(len(offen_neu)), range(len(offen_alt)),
                lambda i, j, g: passt(offen_neu[i], offen_alt[j], g))
            ergebnis |= {offen_neu[i]: offen_alt[j] for i, j in paare.items()}
    return ergebnis
