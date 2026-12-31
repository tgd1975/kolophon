"""Abschnitte auf einer Linie."""


def ueberlappung(a_links: float, a_rechts: float, b_links: float, b_rechts: float) -> float:
    """Schnitt durch Vereinigung zweier Abschnitte, 0 bis 1."""
    schnitt = min(a_rechts, b_rechts) - max(a_links, b_links)
    if schnitt <= 0:
        return 0.0
    return schnitt / (max(a_rechts, b_rechts) - min(a_links, b_links))


def flaechen_ueberlappung(a, b) -> float:
    """Schnitt durch Vereinigung zweier Funde im selben Bild, 0 bis 1."""
    breit = min(a.rechts, b.rechts) - max(a.links, b.links)
    hoch = min(a.unten, b.unten) - max(a.oben, b.oben)
    if breit <= 0 or hoch <= 0:
        return 0.0
    schnitt = breit * hoch
    flaechen = sum((f.rechts - f.links) * (f.unten - f.oben) for f in (a, b))
    return schnitt / (flaechen - schnitt)
