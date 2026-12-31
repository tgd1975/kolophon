"""Abschnitte auf einer Linie."""


def ueberlappung(a_links: float, a_rechts: float, b_links: float, b_rechts: float) -> float:
    """Schnitt durch Vereinigung zweier Abschnitte, 0 bis 1."""
    schnitt = min(a_rechts, b_rechts) - max(a_links, b_links)
    if schnitt <= 0:
        return 0.0
    return schnitt / (max(a_rechts, b_rechts) - min(a_links, b_links))
