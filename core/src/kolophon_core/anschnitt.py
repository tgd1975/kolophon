"""Wo ein Anschnitt am Bildrand liegt, gemessen an seinem Nachbarn im selben Foto.

Nach dem Ausrichten liegen Fotos nur ungefähr aufeinander; freihändig aufgenommen, stimmt die
gemeinsame Skala am Bildrand schlechter als in der Mitte. Ein schmaler Anschnitt verfehlt dann
sein Buch, obwohl er im Foto gleich neben einem Rücken steht, den auch andere Fotos zeigen. Wo
dieser Nachbar nach den anderen Fotos steht, sagt, wie weit das Foto dort daneben liegt.
"""
from collections.abc import Iterable

from .funde import Fund


def freier_teil(
    anschnitt: Fund, nachbarn: Iterable[tuple[Fund, tuple[float, float] | None]]
) -> tuple[float, float] | None:
    """Der Anschnitt, zurechtgerückt und ohne das, was dem Nachbarn gehört.

    `nachbarn`: die ganzen Funde desselben Fotos, je mit linkem und rechtem Rand ihres Rückens
    nach den anderen Fotos; None, wenn ihn sonst keines ganz zeigt.
    None: Daneben steht keiner, auf beiden Seiten steht einer, den nächsten sieht nur dieses Foto,
    oder nichts bleibt übrig.
    """
    davor, danach = [], []
    for fund, anderswo in nachbarn:
        # Wer darüber oder darunter liegt, steht nicht daneben
        if min(anschnitt.unten, fund.unten) <= max(anschnitt.oben, fund.oben):
            continue
        if fund.links < anschnitt.links and fund.rechts < anschnitt.rechts:
            davor.append((fund.rechts, fund.kennung, anderswo and anderswo[1]))
        elif fund.links > anschnitt.links and fund.rechts > anschnitt.rechts:
            danach.append((fund.links, fund.kennung, anderswo and anderswo[0]))
    if bool(davor) == bool(danach):
        return None
    ist, _, soll = max(davor) if davor else min(danach)
    if soll is None:
        return None
    links, rechts = anschnitt.links + soll - ist, anschnitt.rechts + soll - ist
    # Zwei Funde desselben Fotos sind zwei Bücher: Bis zum Rand des Nachbarn reicht sein Rücken
    links, rechts = (max(links, soll), rechts) if davor else (links, min(rechts, soll))
    return (links, rechts) if links < rechts else None
