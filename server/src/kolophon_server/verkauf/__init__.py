"""Was der Server aus den Verkaufstabellen zeigt."""


def standort(zeile: dict) -> dict:
    return {feld: zeile[feld] for feld in ("raum", "kasten", "boden", "reihe", "position")}


def leere_zuerst(*werte) -> tuple:
    """Sortierschlüssel: Reihenfolge des Vertrags, Leeres zuerst."""
    return tuple((wert is not None, wert) for wert in werte)
